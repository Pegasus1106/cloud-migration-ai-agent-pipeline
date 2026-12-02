"""Web API + single-page app for the agentic migration planner.

    uvicorn web.server:app --host 0.0.0.0 --port 8000        # http://localhost:8000

The pipeline itself is unchanged (p1/): this module exposes it over a small REST API, runs each plan in a
background worker, and serves the frontend from web/static. Built for a public demo behind CloudFront:

* optional access code (P1_ACCESS_CODE) on every endpoint that can spend LLM tokens;
* per-client rate limits, upload size/row limits, a cap on concurrent runs;
* the model allow-list comes from the server's configured providers, so visitors cannot pick
  arbitrary (expensive) models or send their own keys;
* optional origin-verify header (P1_ORIGIN_SECRET) so only our CloudFront distribution reaches the origin;
* runs are isolated by random ids and expire from memory after P1_RUN_TTL_MIN minutes.
"""

from __future__ import annotations

import hmac
import io
import json
import os
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

import pandas as pd
from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from p1 import config
from p1 import llm as llm_mod
from p1.core.data import load_and_normalize
from p1.core.graphdb import GraphStore, neo4j_lock
from p1.core.sqlstore import SQLPlanStore
from p1.export import load_plan_into_neo4j
from p1.state import RunConfig
from p1.supervisor import NODE_LABELS, RunOptions, Supervisor
from p1.tracing import Tracer

VERSION = "2.0.0"
STATIC = Path(__file__).resolve().parent / "static"
UPLOAD_DIR = config.RUNS_DIR / "_uploads"
ACCESS_CODE = os.environ.get("P1_ACCESS_CODE", "").strip()
ORIGIN_SECRET = os.environ.get("P1_ORIGIN_SECRET", "").strip()
MAX_UPLOAD_BYTES = int(float(os.environ.get("P1_MAX_UPLOAD_MB", "2")) * 1024 * 1024)
MAX_SERVERS = int(os.environ.get("P1_MAX_SERVERS", "1000"))
MAX_ACTIVE_RUNS = int(os.environ.get("P1_MAX_ACTIVE_RUNS", "3"))
RATE_LIMIT = int(os.environ.get("P1_RATE_LIMIT", "60"))          # LLM-backed requests per window per client
RATE_WINDOW_SEC = int(os.environ.get("P1_RATE_WINDOW_SEC", "600"))
RUN_TTL_SEC = int(os.environ.get("P1_RUN_TTL_MIN", "180")) * 60

DATASETS = {
    "D1": ("Stakeholder sample", "Real stakeholder inventory: cycles, a 45 TB warehouse, legacy OS, gaps",
           config.DATA_DIR / "sample.csv"),
    "D2": ("Synthetic chains", "Long dependency chains and one oversized 30-server data platform",
           config.DATA_DIR / "synthetic_83.csv"),
    "D3_30": ("Enterprise benchmark · 30", "Shared AD/DNS, fan-in databases, replication cycles",
              config.DATA_DIR / "benchmark" / "D3_30.csv"),
    "D3_100": ("Enterprise benchmark · 100", "Larger portfolio with regional/DR copies and data gaps",
               config.DATA_DIR / "benchmark" / "D3_100.csv"),
    "D3_500": ("Enterprise benchmark · 500", "Stress test: 500 servers",
               config.DATA_DIR / "benchmark" / "D3_500.csv"),
}

app = FastAPI(title="Agentic Cloud Migration Planner", version=VERSION, docs_url="/api/docs",
              openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024)


# ============================================================================ security middleware
_hits: dict[str, deque] = defaultdict(deque)
_hits_lock = threading.Lock()
_OPEN = {"/api/health", "/api/meta", "/api/auth"}


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() if fwd else "") or (request.client.host if request.client else "?")


def rate_limited(request: Request, cost: int = 1) -> None:
    key, now = client_ip(request), time.time()
    with _hits_lock:
        q = _hits[key]
        while q and now - q[0] > RATE_WINDOW_SEC:
            q.popleft()
        if len(q) + cost > RATE_LIMIT:
            raise HTTPException(429, f"Rate limit reached ({RATE_LIMIT} AI requests per {RATE_WINDOW_SEC // 60} min). "
                                     "Please wait a few minutes.")
        q.extend([now] * cost)


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    if ORIGIN_SECRET and path != "/api/health" and not hmac.compare_digest(
            request.headers.get("x-origin-verify", ""), ORIGIN_SECRET):
        return JSONResponse({"detail": "Forbidden"}, status_code=403)
    if ACCESS_CODE and path.startswith("/api/") and path not in _OPEN and not path.startswith("/api/docs") \
            and path != "/api/openapi.json":
        code = request.headers.get("x-access-code", "") or request.query_params.get("code", "")
        if not hmac.compare_digest(code, ACCESS_CODE):
            return JSONResponse({"detail": "Access code required"}, status_code=401)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


# ============================================================================ models / datasets
def allowed_models() -> list[dict]:
    """Models visitors may pick: the suggestions of every provider the server has credentials for."""
    out = []
    for key, prov in llm_mod.PROVIDERS.items():
        if llm_mod.missing_credentials(key):
            continue
        for m in dict.fromkeys([llm_mod.default_model(key), *prov.models]):
            out.append({"spec": f"{key}:{m}", "provider": prov.label, "model": m})
    extra = [s.strip() for s in os.environ.get("P1_EXTRA_MODELS", "").split(",") if s.strip()]
    for s in extra:
        p, m = llm_mod.resolve(s)
        if not llm_mod.missing_credentials(p):
            out.append({"spec": f"{p}:{m}", "provider": llm_mod.PROVIDERS[p].label, "model": m})
    blocked = {s.strip() for s in os.environ.get("P1_BLOCKED_MODELS", "").split(",") if s.strip()}
    return [m for m in out if m["spec"] not in blocked]


def pick_model(requested: str | None) -> str | None:
    """Validated model spec, or None when no LLM is configured (rule-only mode)."""
    models = allowed_models()
    if not models:
        return None
    default = llm_mod.describe()
    specs = [m["spec"] for m in models]
    if requested:
        req = llm_mod.describe(requested)
        if req not in specs:
            raise HTTPException(400, f"Model {req} is not enabled on this server.")
        return req
    return default if default in specs else specs[0]


_ds_cache: dict[str, tuple[pd.DataFrame, list, dict]] = {}


def dataset_path(ds_id: str) -> Path:
    if ds_id in DATASETS:
        return DATASETS[ds_id][2]
    if ds_id.startswith("upload-") and ds_id[7:].isalnum():
        p = UPLOAD_DIR / f"{ds_id}.csv"
        if p.exists():
            return p
    raise HTTPException(404, "Unknown dataset")


def load_dataset(ds_id: str):
    if ds_id not in _ds_cache:
        _ds_cache[ds_id] = load_and_normalize(dataset_path(ds_id))
    return _ds_cache[ds_id]


def dataset_card(ds_id: str, label: str, blurb: str) -> dict:
    df, _, q = load_dataset(ds_id)
    return {"id": ds_id, "label": label, "blurb": blurb, "servers": q["servers_after_dedup"],
            "dependencies": q["edge_count"], "apps": q["app_count"],
            "transfer_tb": round(q["total_transfer_gb"] / 1000, 1), "incomplete": q["rows_flagged_for_manual_audit"]}


# ============================================================================ run registry
class RunHandle:
    def __init__(self, sup: Supervisor, dataset_id: str):
        self.sup, self.dataset_id = sup, dataset_id
        self.status = "running"            # running | review | done | error
        self.events: list[dict] = []
        self.error: str | None = None
        self.created = self.touched = time.time()
        self.lock = threading.Lock()
        self.approved: dict | None = None

    def drive(self, gen) -> None:
        def work():
            try:
                for ev in gen:
                    self.events.append(ev)
                self.status = "review" if self.sup.interrupt_payload else "done"
            except Exception as exc:  # noqa: BLE001 - surfaced to the UI
                self.status, self.error = "error", f"{type(exc).__name__}: {str(exc)[:400]}"
        self.status = "running"
        threading.Thread(target=work, daemon=True, name=f"run-{self.sup.run_id}").start()


RUNS: dict[str, RunHandle] = {}
CHATS: dict[str, dict] = {}
_reg_lock = threading.Lock()


def _expire() -> None:
    now = time.time()
    with _reg_lock:
        for reg in (RUNS, CHATS):
            for k in [k for k, v in reg.items() if now - (v.touched if isinstance(v, RunHandle) else v["touched"]) > RUN_TTL_SEC
                      and not (isinstance(v, RunHandle) and v.status == "running")]:
                reg.pop(k, None)


def get_run(run_id: str) -> RunHandle:
    h = RUNS.get(run_id)
    if h is None:
        raise HTTPException(404, "Run not found or expired")
    h.touched = time.time()
    return h


# ============================================================================ endpoints: meta
@app.get("/api/health")
def health():
    try:
        with GraphStore() as gs:
            neo = gs.ping()
    except Exception:  # noqa: BLE001
        neo = False
    models = allowed_models()
    return {"ok": True, "version": VERSION, "llm_ready": bool(models), "default_model": pick_model(None),
            "neo4j": neo, "auth_required": bool(ACCESS_CODE),
            "active_runs": sum(h.status == "running" for h in RUNS.values())}


@app.post("/api/auth")
def auth(payload: dict = Body(...)):
    ok = not ACCESS_CODE or hmac.compare_digest(str(payload.get("code", "")), ACCESS_CODE)
    if not ok:
        raise HTTPException(401, "Wrong access code")
    return {"ok": True}


@app.get("/api/meta")
def meta():
    return {"version": VERSION, "auth_required": bool(ACCESS_CODE), "models": allowed_models(),
            "default_model": pick_model(None), "node_labels": NODE_LABELS,
            "limits": {"max_upload_mb": MAX_UPLOAD_BYTES / 1024 / 1024, "max_servers": MAX_SERVERS,
                       "rate_limit": RATE_LIMIT, "rate_window_min": RATE_WINDOW_SEC // 60},
            "defaults": RunConfig().model_dump(include={"max_transfer_gb", "target_cloud", "pilot_max_servers",
                                                        "pilot_max_gb"})}


@app.get("/api/datasets")
def datasets():
    return [dataset_card(k, v[0], v[1]) for k, v in DATASETS.items()]


@app.get("/api/datasets/{ds_id}")
def dataset_detail(ds_id: str):
    df, edges, q = load_dataset(ds_id)
    label = DATASETS[ds_id][0] if ds_id in DATASETS else "Uploaded inventory"
    card = {"id": ds_id, "label": label, "servers": q["servers_after_dedup"], "dependencies": q["edge_count"],
            "apps": q["app_count"], "transfer_tb": round(q["total_transfer_gb"] / 1000, 1),
            "incomplete": q["rows_flagged_for_manual_audit"]}
    apps = df.groupby("App_Name").agg(servers=("Server_ID", "count"), gb=("Transfer_GB", "sum"),
                                      early=("Early_Migration_Requested", "max")).reset_index()
    return {**card, "quality": q,
            "applications": [{"name": r.App_Name, "servers": int(r.servers), "gb": float(r.gb), "early_flag": bool(r.early)}
                             for r in apps.itertuples()],
            "server_ids": sorted(df["Server_ID"].tolist()),
            "preview": json.loads(df.head(12)[["Server_ID", "Hostname", "App_Name", "OS_Version", "Allocated_vCPU",
                                               "Allocated_RAM_GB", "Transfer_GB"]].to_json(orient="records"))}


@app.post("/api/datasets")
async def upload(file: UploadFile = File(...)):
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File too large (max {MAX_UPLOAD_BYTES // 1024 // 1024} MB)")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    ds_id = f"upload-{uuid.uuid4().hex[:12]}"
    path = UPLOAD_DIR / f"{ds_id}.csv"
    try:
        pd.read_csv(io.BytesIO(raw), nrows=5)
        path.write_bytes(raw)
        df, _, q = load_and_normalize(path)
    except Exception as exc:  # noqa: BLE001
        path.unlink(missing_ok=True)
        raise HTTPException(400, f"Could not read this CSV: {str(exc)[:300]}. Use the columns of data/sample.csv.") from exc
    if q["servers_after_dedup"] > MAX_SERVERS:
        path.unlink(missing_ok=True)
        raise HTTPException(400, f"Too many servers ({q['servers_after_dedup']}); this demo accepts up to {MAX_SERVERS}.")
    _ds_cache[ds_id] = (df, _, q)
    return dataset_detail(ds_id)


# ============================================================================ endpoints: agents
@app.post("/api/chat")
def chat(request: Request, payload: dict = Body(...)):
    """One turn with the Constraint Agent. Returns its reply and, when ready, a validated proposal."""
    _expire()
    msg = str(payload.get("message", "")).strip()[:2000]
    if not msg:
        raise HTTPException(400, "Empty message")
    model = pick_model(payload.get("model"))
    if model is None:
        raise HTTPException(503, "No LLM is configured on this server; use the form instead.")
    ds_id = payload.get("dataset_id") or "D1"
    sid = payload.get("session_id")
    sess = CHATS.get(sid) if sid else None
    if sess is None or sess["dataset_id"] != ds_id or sess["model"] != model:
        from p1.agents.constraint_agent import ConstraintAgent
        df, _, _ = load_dataset(ds_id)
        sid = uuid.uuid4().hex
        sess = {"agent": ConstraintAgent(df, Tracer(f"web-constraints-{sid[:8]}"), model), "dataset_id": ds_id,
                "model": model, "history": [], "touched": time.time(), "lock": threading.Lock()}
        CHATS[sid] = sess
    rate_limited(request)
    with sess["lock"]:
        sess["touched"] = time.time()
        t = time.time()
        try:
            turn = sess["agent"].send(msg)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(502, f"The model provider returned an error: {type(exc).__name__}: {str(exc)[:300]}") from exc
        sess["history"] += [{"role": "user", "content": msg}, {"role": "assistant", "content": turn["reply"]}]
    proposed = turn["proposed"].model_dump(exclude={"confirmed", "confirmed_by"}) if turn["proposed"] is not None else None
    return {"session_id": sid, "reply": turn["reply"], "status": turn["status"], "proposed": proposed,
            "warnings": turn.get("warnings") or [], "latency_ms": int((time.time() - t) * 1000), "model": model}


@app.post("/api/llm/check")
def llm_check(request: Request, payload: dict = Body(default={})):
    model = pick_model(payload.get("model"))
    if model is None:
        raise HTTPException(503, "No LLM is configured on this server.")
    rate_limited(request, cost=3)
    return llm_mod.check_connection(model)


# ============================================================================ endpoints: runs
@app.post("/api/runs")
def start_run(request: Request, payload: dict = Body(...)):
    _expire()
    if sum(h.status == "running" for h in RUNS.values()) >= MAX_ACTIVE_RUNS:
        raise HTTPException(429, "The planner is busy with other runs; try again in a minute.")
    ds_id = payload.get("dataset_id") or "D1"
    path = dataset_path(ds_id)
    opts_in = payload.get("options") or {}
    use_llm = bool(opts_in.get("use_llm", True))
    model = pick_model(payload.get("model")) if use_llm else None
    if model is None:
        use_llm = False
    cfg_in = dict(payload.get("config") or {})
    cfg_in.pop("confirmed", None)
    cfg_in.pop("confirmed_by", None)
    try:
        cfg = RunConfig(**cfg_in, confirmed=True,
                        confirmed_by=f"user (web app, {client_ip(request)}) at {datetime.now():%Y-%m-%d %H:%M:%S}")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Invalid configuration: {str(exc)[:300]}") from exc
    if use_llm:
        rate_limited(request, cost=5)
    opts = RunOptions(review_mode="interactive", enable_repair=bool(opts_in.get("repair", True)),
                      allow_same_wave=bool(opts_in.get("same_wave", True)), use_llm=use_llm, model=model,
                      explain=bool(opts_in.get("explain", True)),
                      use_neo4j=os.environ.get("P1_USE_NEO4J", "1") == "1")
    run_id = f"{ds_id}-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    sup = Supervisor(path, cfg, opts, run_id=run_id)
    sid = payload.get("chat_session_id")
    if sid and sid in CHATS:
        sess = CHATS[sid]
        (sup.out_dir / "constraint_chat.json").write_text(json.dumps(sess["history"], indent=2), encoding="utf-8")
        (sup.out_dir / "constraint_trace.jsonl").write_text(
            "\n".join(json.dumps(e, default=str) for e in sess["agent"].tracer.events) + "\n", encoding="utf-8")
    h = RunHandle(sup, ds_id)
    RUNS[run_id] = h
    h.drive(sup.stream())
    return {"run_id": run_id, "model": model, "use_llm": use_llm}


def _summary(h: RunHandle) -> dict | None:
    st = h.sup.state or {}
    if not st.get("validation"):
        return None
    m, f = st["validation"]["metrics"], st.get("finops") or {}
    return {"status": st.get("status"), "stop_reason": st.get("stop_reason"), "metrics": m,
            "finops": {k: f.get(k) for k in ("total_current_monthly", "total_aws_monthly", "total_savings_monthly",
                                            "savings_pct", "disclaimer") if k in f},
            "passed": st["validation"].get("passed"), "engine": (st.get("graph_stats") or {}).get("engine")}


@app.get("/api/runs/{run_id}")
def run_status(run_id: str, since: int = 0):
    h = get_run(run_id)
    payload = h.sup.interrupt_payload if h.status == "review" else None
    return {"run_id": run_id, "status": h.status, "error": h.error, "events": h.events[since:], "event_count": len(h.events),
            "review": payload, "summary": _summary(h) if h.status in ("done", "review") else None,
            "model": h.sup.opt.model if h.sup.opt.use_llm else None, "dataset_id": h.dataset_id,
            "approved": h.approved, "elapsed_sec": round(time.time() - h.sup.started, 1)}


@app.post("/api/runs/{run_id}/review")
def submit_review(run_id: str, payload: dict = Body(...)):
    h = get_run(run_id)
    with h.lock:
        if h.status != "review" or not h.sup.interrupt_payload:
            raise HTTPException(409, "This run is not waiting for review")
        items = {i["id"]: i for i in h.sup.interrupt_payload["items"]}
        decisions = {}
        for iid, d in (payload.get("decisions") or {}).items():
            if iid not in items:
                continue
            action = str((d or {}).get("action", ""))
            if action not in items[iid]["allowed_actions"]:
                raise HTTPException(400, f"Action '{action}' is not allowed for {iid}")
            decisions[iid] = {"action": action, "comment": str((d or {}).get("comment", ""))[:500]}
        for iid, item in items.items():  # unanswered items take the drafted recommendation
            decisions.setdefault(iid, {"action": item.get("recommended_action") or item["allowed_actions"][0],
                                       "comment": "defaulted to recommendation"})
        h.drive(h.sup.resume(decisions))
    return {"ok": True}


@app.post("/api/runs/{run_id}/approve")
def approve(run_id: str, request: Request):
    h = get_run(run_id)
    if h.status != "done" or (h.sup.state or {}).get("status") != "ready_for_approval":
        raise HTTPException(409, "Only a validated plan can be approved")
    log_path = h.sup.out_dir / "run_log.json"
    log = json.loads(log_path.read_text(encoding="utf-8"))
    h.approved = {"by": f"user (web app, {client_ip(request)})", "at": datetime.now().isoformat(timespec="seconds")}
    log.update(status="approved", approved_by=h.approved["by"], approved_at=h.approved["at"])
    log_path.write_text(json.dumps(log, indent=2), encoding="utf-8")
    return h.approved


def _num(v):
    try:
        return None if v is None or v != v else float(v)
    except (TypeError, ValueError):
        return None


@app.get("/api/runs/{run_id}/plan")
def plan(run_id: str):
    h = get_run(run_id)
    st = h.sup.state or {}
    if h.status != "done" or not st.get("outputs"):
        raise HTTPException(409, "The plan is not ready yet")
    servers = [s for s in st["servers"]]
    cols = ["Server_ID", "Hostname", "App_Name", "OS_Version", "Business_Tags", "Allocated_vCPU", "Allocated_RAM_GB",
            "Transfer_GB", "Target_Size", "Size_Source", "Current_Monthly_Cost", "AWS_Monthly_Cost", "Savings_Amount",
            "License_Note", "Risk_Level", "Risk_Score", "Risk_Factor_Codes", "Risk_Explanation", "Inbound_Degree",
            "Outbound_Degree", "Wave_ID", "Early_Related", "Pilot", "Excluded", "SCC_Size", "requires_manual_audit"]
    rows = [{c: s.get(c) for c in cols} for s in servers]
    limit = st["config"]["max_transfer_gb"]
    waves: dict[int, dict] = {}
    for s in servers:
        w = s.get("Wave_ID")
        if w is None:
            continue
        d = waves.setdefault(int(w), {"wave": int(w), "servers": 0, "gb": 0.0, "apps": set(), "high_risk": 0,
                                      "pilot": False, "early": False, "aws_monthly": 0.0})
        d["servers"] += 1
        d["gb"] += float(s.get("Transfer_GB") or 0)
        d["apps"].add(s.get("App_Name"))
        d["high_risk"] += s.get("Risk_Level") == "High"
        d["pilot"] |= bool(s.get("Pilot"))
        d["early"] |= bool(s.get("Early_Related"))
        d["aws_monthly"] += float(s.get("AWS_Monthly_Cost") or 0)
    expl = (st.get("explanations") or {}).get("waves", {})
    tt = ((st.get("validation") or {}).get("checks") or {}).get("transfer_time") or {}
    tt_wave = {r["wave"]: r for r in tt.get("waves", [])}
    wave_list = []
    for w in sorted(waves):
        d = waves[w]
        e = expl.get(str(w)) or expl.get(w) or {}
        t = tt_wave.get(w, {})
        wave_list.append({**d, "apps": sorted(a for a in d["apps"] if a), "gb": round(d["gb"], 1),
                          "aws_monthly": round(d["aws_monthly"], 2), "over_limit": d["gb"] > limit + 1e-6,
                          "explanation": e.get("text"), "explanation_source": e.get("source"),
                          "transfer_hours": t.get("hours"), "fits_window": t.get("fits_window"),
                          "preseed_gb": t.get("preseed_gb")})
    return {"run_id": run_id, "config": st["config"], "limit_gb": limit, "summary": _summary(h), "waves": wave_list,
            "transfer_time": {k: v for k, v in tt.items() if k != "waves"} or None,
            "servers": json.loads(json.dumps(rows, default=str)), "edges": st["edges"],
            "graph_stats": {k: v for k, v in (st.get("graph_stats") or {}).items() if k not in ("cycles",)},
            "cycles": (st.get("graph_stats") or {}).get("cycles", [])[:20],
            "review_decisions": st.get("review_decisions") or [], "repair_log": st.get("repair_log") or [],
            "quality": st.get("quality"), "approved": h.approved}


@app.post("/api/runs/{run_id}/ask")
def ask_plan(run_id: str, request: Request, payload: dict = Body(...)):
    h = get_run(run_id)
    st = h.sup.state or {}
    if h.status != "done" or not st.get("outputs"):
        raise HTTPException(409, "Run the planner first")
    q = str(payload.get("question", "")).strip()[:500]
    if not q:
        raise HTTPException(400, "Empty question")
    model = pick_model(payload.get("model") or h.sup.opt.model)
    if model is None:
        raise HTTPException(503, "No LLM is configured on this server.")
    rate_limited(request)
    from p1.agents.qa_agent import ask
    use_graph = st["graph_stats"].get("engine") == "neo4j-gds"
    if use_graph:
        try:
            with neo4j_lock():
                load_plan_into_neo4j(st)
                with GraphStore() as store:
                    res = ask(q, store, h.sup.tracer, model)
        except Exception:  # noqa: BLE001 - Neo4j went away: answer from SQLite instead
            use_graph = False
    if not use_graph:
        with SQLPlanStore(st) as store:
            res = ask(q, store, h.sup.tracer, model)
    res.pop("queries", None)
    res["engine"] = "neo4j" if use_graph else "sqlite"
    return json.loads(json.dumps(res, default=str))


@app.get("/api/runs/{run_id}/trace")
def trace(run_id: str):
    h = get_run(run_id)
    s = h.sup.tracer.summary()
    timings = (h.sup.state or {}).get("timings") or {}
    keep = ("ts", "kind", "name", "agent", "status", "model", "latency_ms", "tokens_in", "tokens_out", "input",
            "output", "error", "reason", "progress")
    events = [{k: e.get(k) for k in keep if e.get(k) is not None} for e in h.sup.tracer.events[-400:]]
    return json.loads(json.dumps({"summary": s, "timings": [{"node": NODE_LABELS.get(k, k), "ms": v}
                                                            for k, v in timings.items()],
                                  "events": events}, default=str))


FILES = {"plan.csv": "plan_csv", "explanations.md": "explanations_md", "run_log.json": "run_log"}


@app.get("/api/runs/{run_id}/files/{name}")
def download(run_id: str, name: str):
    h = get_run(run_id)
    outs = (h.sup.state or {}).get("outputs") or {}
    if name in FILES and outs.get(FILES[name]):
        path = Path(outs[FILES[name]])
    elif name in ("trace.jsonl", "validation_report.json", "wave_summary.json", "finops_summary.json"):
        path = h.sup.out_dir / name
    else:
        raise HTTPException(404, "Unknown file")
    if not path.exists():
        raise HTTPException(404, "File not written yet")
    return FileResponse(path, filename=f"{run_id}-{name}")


# ============================================================================ static frontend
if STATIC.exists():
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
