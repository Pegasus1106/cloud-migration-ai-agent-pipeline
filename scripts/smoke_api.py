"""End-to-end smoke test of the web API against a running server (real LLM calls if configured).

    python scripts/smoke_api.py [--base http://127.0.0.1:8000] [--code ACCESS_CODE] [--no-llm]

Walks the same path a visitor takes: datasets -> constraint chat -> run -> human review -> plan -> ask -> trace.
Exit code 0 = every step worked.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--code", default="")
    ap.add_argument("--dataset", default="D1")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args()

    def call(path, body=None, method=None):
        req = urllib.request.Request(a.base.rstrip("/") + "/api/" + path, method=method or ("POST" if body is not None else "GET"))
        if a.code:
            req.add_header("X-Access-Code", a.code)
        data = None
        if body is not None:
            req.add_header("Content-Type", "application/json")
            data = json.dumps(body).encode()
        try:
            with urllib.request.urlopen(req, data=data, timeout=180) as r:
                return json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            raise SystemExit(f"FAIL {path}: HTTP {e.code} {e.read()[:300]!r}") from e

    t0 = time.time()
    h = call("health")
    print(f"health: llm_ready={h['llm_ready']} model={h['default_model']} neo4j={h['neo4j']} auth={h['auth_required']}")
    ds = call("datasets")
    print(f"datasets: {[d['id'] for d in ds]}")
    detail = call(f"datasets/{a.dataset}")
    print(f"{a.dataset}: {detail['servers']} servers, {len(detail['applications'])} apps")

    use_llm = h["llm_ready"] and not a.no_llm
    cfg = {"max_transfer_gb": 3000, "pilot_wave": True}
    sid = None
    if use_llm:
        t = time.time()
        r = call("chat", {"dataset_id": a.dataset, "message": "Keep each wave under 3 TB, move the CRM and payment "
                                                              "gateway apps early, and start with a small pilot wave."})
        sid = r["session_id"]
        print(f"chat ({time.time() - t:.1f}s, {r['status']}): {r['reply'][:160]!r}")
        if r["proposed"]:
            cfg = r["proposed"]
            print(f"  proposed: limit={cfg['max_transfer_gb']} early_apps={cfg['early_app_names']} pilot={cfg['pilot_wave']}")
    run = call("runs", {"dataset_id": a.dataset, "config": cfg, "chat_session_id": sid,
                        "options": {"use_llm": use_llm, "repair": True, "explain": True, "same_wave": True}})
    rid = run["run_id"]
    print(f"run {rid} model={run['model']}")
    seen, deadline = 0, time.time() + a.timeout
    while time.time() < deadline:
        st = call(f"runs/{rid}?since={seen}")
        for ev in st["events"]:
            print(f"  [{ev['status']:>7}] {ev['label']:<30} {ev['progress']}")
        seen += len(st["events"])
        if st["status"] == "review":
            items = st["review"]["items"]
            print(f"  review: {len(items)} items -> accepting recommendations")
            call(f"runs/{rid}/review", {"decisions": {i["id"]: {"action": i["recommended_action"]} for i in items}})
        elif st["status"] in ("done", "error"):
            break
        time.sleep(1.5)
    if st["status"] != "done":
        print(f"FAIL run status {st['status']}: {st.get('error')}")
        return 1
    m = st["summary"]["metrics"]
    print(f"done: passed={st['summary']['passed']} waves={m['wave_count']} early={m['early_satisfied_pct']}% "
          f"split={m['cross_wave_edges']}/{m['dependency_edges']}")
    plan = call(f"runs/{rid}/plan")
    print(f"plan: {len(plan['waves'])} waves, {len(plan['servers'])} servers, "
          f"explained={sum(1 for w in plan['waves'] if w['explanation'])}")
    if use_llm:
        t = time.time()
        qa = call(f"runs/{rid}/ask", {"question": "How many servers are in wave 0?"})
        print(f"ask ({time.time() - t:.1f}s, {qa['engine']}): {qa['answer']!r}  query={qa['cypher']!r}")
    tr = call(f"runs/{rid}/trace")
    s = tr["summary"]
    print(f"trace: {s['llm_calls']} LLM calls, {s['tool_calls']} tool calls, {s['fallbacks']} fallbacks, "
          f"{s['tokens_in'] + s['tokens_out']} tokens")
    if plan["summary"]["passed"]:
        call(f"runs/{rid}/approve", {})
        print("approved")
    print(f"OK in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
