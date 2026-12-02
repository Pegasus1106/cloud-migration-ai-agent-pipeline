/* Migration Planner web app: dependency-free SPA over the FastAPI backend (web/server.py).
   Everything rendered from the API or the model passes through esc() before reaching innerHTML. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const md = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
const fmtN = (v, d = 0) => (v == null || isNaN(v) ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }));
const fmtUSD = (v) => (v == null ? "—" : "$" + fmtN(v));
const fmtGB = (v) => (v == null ? "—" : v >= 1000 ? fmtN(v / 1000, 1) + " TB" : fmtN(v) + " GB");
const pct = (v) => (v == null ? "—" : fmtN(v, v % 1 ? 1 : 0) + "%");
const store = {
  get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { sessionStorage.setItem(k, v); } catch { /* private mode */ } },
};

const C = { blue: "#2f6db5", orange: "#d9711c", aqua: "#2a9d8f", critical: "#c0392b", good: "#2e7d32", warn: "#d4a017",
  violet: "#8c1d40", ink: "#191919", ink2: "#484848", ink3: "#747474", grid: "#ececec", soft: "#e3edf8" };

const STEPS = [
  { id: "data", t: "Inventory", s: "Pick or upload servers" },
  { id: "constraints", t: "Constraints", s: "Chat with the agent" },
  { id: "run", t: "Run & review", s: "Agents + your decisions" },
  { id: "plan", t: "Migration plan", s: "Waves, costs, risks" },
  { id: "graph", t: "Dependency map", s: "Who moves with whom" },
  { id: "ask", t: "Ask the plan", s: "Questions in English" },
  { id: "audit", t: "Audit trail", s: "Every AI action" },
];

const S = {
  code: store.get("p1code") || "", meta: null, health: null, datasets: [], dsId: null, ds: null, model: null,
  chat: { sid: null, msgs: [], busy: false }, form: null, warnings: [], confirmed: null,
  runId: null, run: null, events: [], plan: null, trace: null, qa: [], qaBusy: false, view: "home", lastView: null, poll: null,
  offline: false,
  table: { q: "", wave: "", risk: "", sort: "Wave_ID", dir: 1 }, graphApps: null,
};

// ------------------------------------------------------------------------------------------- api
class AuthCancelled extends Error {}

async function api(path, { method = "GET", body, form } = {}) {
  const headers = {};
  if (S.code) headers["X-Access-Code"] = S.code;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  const r = await fetch("api/" + path, { method, headers, body: payload });
  if (r.status === 401 && path !== "auth") {
    if (await askCode()) return api(path, { method, body, form });
    throw new AuthCancelled("Access code required");
  }
  let data = null;
  try { data = await r.json(); } catch { /* empty */ }
  if (!r.ok) throw new Error((data && data.detail) || `${r.status} ${r.statusText}`);
  return data;
}

// Resolves true once a valid code is stored, false if the visitor closes the dialog (Esc) instead.
// Concurrent 401s share one prompt.
let authPending = null;
function askCode() {
  if (authPending) return authPending;
  authPending = new Promise((resolve) => {
    const dlg = $("#auth-dialog");
    let ok = false;
    $("#auth-error").textContent = "";
    $("#auth-form").onsubmit = async (e) => {
      e.preventDefault();
      const code = $("#auth-code").value.trim();
      try {
        await api("auth", { method: "POST", body: { code } });
        S.code = code; store.set("p1code", code); ok = true; dlg.close();
      } catch (err) { $("#auth-error").textContent = err.message; }
    };
    dlg.onclose = () => resolve(ok);
    if (!dlg.open) dlg.showModal();
    $("#auth-code").focus();
  }).finally(() => { authPending = null; });
  return authPending;
}

let toastT;
function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast show" + (err ? " err" : "");
  clearTimeout(toastT); toastT = setTimeout(() => (t.className = "toast"), err ? 6000 : 3200);
}

// tooltip on any [data-tip]
document.addEventListener("mousemove", (e) => {
  const el = e.target.closest("[data-tip]");
  const tip = $("#tooltip");
  if (!el) { tip.classList.remove("show"); return; }
  tip.innerHTML = el.getAttribute("data-tip");
  const x = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 10);
  const y = Math.min(e.clientY + 14, window.innerHeight - tip.offsetHeight - 10);
  tip.style.left = x + "px"; tip.style.top = y + "px"; tip.classList.add("show");
});

// ------------------------------------------------------------------------------------------- nav
function stepState(id) {
  const planReady = !!S.plan;
  switch (id) {
    case "home": return { on: true, done: false };
    case "data": return { on: true, done: !!S.dsId };
    case "constraints": return { on: !!S.dsId, done: !!S.confirmed };
    case "run": return { on: !!S.confirmed, done: planReady };
    case "plan": case "graph": case "ask": return { on: planReady, done: false };
    case "audit": return { on: !!S.runId, done: false };
  }
  return { on: false };
}

function renderNav() {
  const nav = $("#steps");
  nav.innerHTML = STEPS.map((st, i) => {
      const s = stepState(st.id);
      return `<button class="step ${S.view === st.id ? "active" : ""} ${s.done ? "done" : ""}" data-go="${st.id}" ${s.on ? "" : "disabled"}
        ${S.view === st.id ? 'aria-current="step"' : ""}><span class="num">${s.done ? "✓" : i + 1}</span><span>${st.t}<small>${st.s}</small></span></button>`;
    }).join("") + `<div class="foot">LLM agents decide &amp; explain; deterministic tools compute &amp; validate. Nothing is planned
    until you confirm.</div>`;
  if (window.matchMedia("(max-width: 900px)").matches) $(".step.active", nav)?.scrollIntoView({ block: "nearest", inline: "center" });
}

const head = (n, title, desc = "", right = "") => `<div class="view-head"><div><div class="eyebrow">Step ${n} of ${STEPS.length}</div>
  <h1>${title}</h1>${desc ? `<p>${desc}</p>` : ""}</div>${right}</div>`;

function go(view) {
  if (!stepState(view).on) return;
  S.view = view;
  document.body.dataset.view = view;
  if (view === "home") { renderHome(); window.scrollTo({ top: 0, behavior: "instant" }); return; }
  S.lastView = view;
  renderNav();
  const r = { data: viewData, constraints: viewConstraints, run: viewRun, plan: viewPlan, graph: viewGraph, ask: viewAsk, audit: viewAudit }[view];
  r();
  $("#view").focus({ preventScroll: true });
  window.scrollTo({ top: 0, behavior: "instant" });
}

document.addEventListener("click", (e) => {
  const u = e.target.closest("[data-unlock]");
  if (u) { e.preventDefault(); unlock(); return; }
  const s = e.target.closest("[data-start]");
  if (s) { e.preventDefault(); startPlanning(s.dataset.start || null); return; }
  const g = e.target.closest("[data-go]");
  if (g && !g.disabled) { if (g.tagName === "A") e.preventDefault(); go(g.dataset.go); }
});

// ------------------------------------------------------------------------------------------- home
const locked = () => !!S.meta?.auth_required && !S.code;

async function loadDatasets(prompt) {
  if (S.datasets.length) return true;
  if (locked() && !prompt) return false;
  try { S.datasets = await api("datasets"); return true; }
  catch (e) { if (prompt && !(e instanceof AuthCancelled)) toast(e.message, true); return false; }
}

async function unlock() {
  if (await loadDatasets(true)) renderHome();
}

async function startPlanning(dsId) {
  if (!(await loadDatasets(true))) return;
  if (dsId) { go("data"); await selectDataset(dsId); return; }
  go(S.lastView && stepState(S.lastView).on ? S.lastView : "data");
}

function renderHome() {
  const box = $("#home-ds");
  if (S.offline) { box.innerHTML = `<p>The planner can't be reached right now. Please try again in a minute.</p>`; return; }
  if (locked() && !S.datasets.length) {
    box.innerHTML = `<p>Enter the access code from the poster to load the sample inventories. The QR code on the poster logs you
      in automatically.</p><p><button class="btn" data-unlock>Enter access code</button></p>`;
    return;
  }
  if (!S.datasets.length) return; // still loading
  box.innerHTML = `<table class="plain samples"><thead><tr><th class="c-id">ID</th><th>Inventory</th><th class="num hide-sm">Servers</th>
    <th class="num hide-sm">Dependencies</th><th class="num hide-sm">Data</th><th></th></tr></thead>
    <tbody>${S.datasets.filter((d) => !d.id.startsWith("upload-")).map((d) => `<tr>
      <td class="c-id">${esc(d.id)}</td><td><b>${esc(d.label)}</b><br><span class="small muted">${esc(d.blurb)}</span></td>
      <td class="num hide-sm">${fmtN(d.servers)}</td><td class="num hide-sm">${fmtN(d.dependencies)}</td>
      <td class="num hide-sm">${esc(d.transfer_tb)} TB</td>
      <td><button class="btn btn-sm ds" data-ds="${esc(d.id)}" data-start="${esc(d.id)}">Plan this</button></td></tr>`).join("")}
    </tbody></table>
    <p class="small">You can also upload your own discovery CSV in the planner (same columns as <code>data/sample.csv</code>, up to
      ${fmtN(S.meta?.limits?.max_servers ?? 1000)} servers and ${esc(S.meta?.limits?.max_upload_mb ?? 2)} MB).</p>`;
}

// ------------------------------------------------------------------------------------------- boot
async function boot() {
  const qs = new URLSearchParams(location.search);
  if (qs.get("code")) {  // poster QR codes carry the access code; keep it out of the address bar afterwards
    S.code = qs.get("code"); store.set("p1code", S.code);
    qs.delete("code"); history.replaceState(null, "", location.pathname + (qs.toString() ? "?" + qs : "") + location.hash);
  }
  go("home"); // the overview renders at once; the access code is asked for only when the visitor starts planning
  try {
    S.meta = await api("meta");
    S.health = await api("health");
  } catch (e) { S.offline = true; toast("Cannot reach the server: " + e.message, true); }
  S.model = S.meta?.default_model || null;
  const mb = $("#model-badge");
  if (S.model) { mb.className = "badge badge-good"; mb.textContent = modelName(S.model); mb.title = S.model; }
  else { mb.className = "badge badge-warn"; mb.textContent = "rule-only mode"; }
  const gb = $("#graph-badge");
  gb.className = "badge " + (S.health?.neo4j ? "badge-good" : "badge-muted") + " hide-sm";
  gb.textContent = S.health?.neo4j ? "Neo4j graph" : "networkx + SQLite";
  if (!S.offline) await loadDatasets(false);
  if (S.view === "home") renderHome();
}

function modelName(spec) {
  if (!spec) return "rules";
  const [p, m] = [spec.split(":")[0], spec.split(":").slice(1).join(":")];
  const nice = m.replace(/^us\./, "").replace(/-v\d+:\d+$/, "").replace(/-\d{8}$/, "").replace(/^(amazon|anthropic)\./, "");
  return `${{ bedrock: "Bedrock", openai: "OpenAI", gemini: "Gemini", asu: "ASU Voyager" }[p] || p} · ${nice}`;
}

// ============================================================================ 1. data
function viewData() {
  const ds = S.datasets;
  $("#view").innerHTML = `
    ${head(1, "Choose an inventory", "Start with a sample portfolio or upload a discovery CSV (same columns as <code>data/sample.csv</code>).")}
    <div class="ds-grid">
      ${ds.map((d) => `<button class="ds ${S.dsId === d.id ? "sel" : ""}" data-ds="${esc(d.id)}">
        <div class="tag">${esc(d.id.replace("_", "·"))}</div><h3>${esc(d.label)}</h3><p>${esc(d.blurb)}</p>
        <div class="meta">${fmtN(d.servers)} servers · ${fmtN(d.dependencies)} deps · ${d.transfer_tb} TB</div></button>`).join("")}
      <label class="drop" id="drop"><input type="file" id="file" accept=".csv,text/csv">
        <div><b>Upload CSV</b><div class="small muted">drag &amp; drop or click · max ${S.meta?.limits?.max_upload_mb ?? 2} MB,
          ${fmtN(S.meta?.limits?.max_servers ?? 1000)} servers</div></div></label>
    </div>
    <div id="ds-detail" style="margin-top:18px"></div>`;
  $$("[data-ds]", $("#view")).forEach((b) => (b.onclick = () => selectDataset(b.dataset.ds)));
  const drop = $("#drop"), file = $("#file");
  file.onchange = () => file.files[0] && upload(file.files[0]);
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); e.dataTransfer.files[0] && upload(e.dataTransfer.files[0]); };
  if (S.ds) renderDsDetail();
}

async function selectDataset(id) {
  if (S.dsId !== id) resetAfterData();
  S.dsId = id;
  $$("[data-ds]").forEach((b) => b.classList.toggle("sel", b.dataset.ds === id));
  $("#ds-detail").innerHTML = `<div class="card"><span class="spin"></span> Loading…</div>`;
  try { S.ds = await api("datasets/" + encodeURIComponent(id)); } catch (e) { toast(e.message, true); return; }
  renderDsDetail(); renderNav();
}

async function upload(f) {
  const fd = new FormData(); fd.append("file", f);
  $("#ds-detail").innerHTML = `<div class="card"><span class="spin"></span> Validating ${esc(f.name)}…</div>`;
  try {
    const d = await api("datasets", { method: "POST", form: fd });
    resetAfterData(); S.dsId = d.id; S.ds = d;
    S.datasets = S.datasets.filter((x) => !x.id.startsWith("upload-"));
    S.datasets.push({ id: d.id, label: f.name, blurb: "Uploaded inventory", servers: d.servers, dependencies: d.dependencies,
      transfer_tb: d.transfer_tb });
    viewData(); renderNav(); toast("Inventory uploaded and validated");
  } catch (e) { $("#ds-detail").innerHTML = ""; toast(e.message, true); }
}

function resetAfterData() {
  stopPoll();
  Object.assign(S, { ds: null, chat: { sid: null, msgs: [], busy: false }, form: null, warnings: [], confirmed: null,
    runId: null, run: null, events: [], plan: null, trace: null, qa: [], graphApps: null });
}

function renderDsDetail() {
  const d = S.ds;
  const apps = [...d.applications].sort((a, b) => b.gb - a.gb);
  $("#ds-detail").innerHTML = `
    <div class="kpis">
      ${kpi(fmtN(d.servers), "servers", C.blue)}${kpi(fmtN(d.dependencies), "dependencies", C.orange)}
      ${kpi(fmtN(d.apps), "applications", C.aqua)}${kpi(d.transfer_tb + " TB", "to transfer", C.violet)}
      ${kpi(fmtN(d.incomplete), "incomplete records", C.critical)}
    </div>
    <div class="grid g2">
      <div class="card"><h2>Applications</h2><p class="sub">Largest first. <span class="pill blue">early</span> = flagged for early migration in the CSV.</p>
        <div class="table-wrap" style="max-height:300px"><table class="t"><thead><tr><th>Application</th><th>Servers</th><th>Volume</th></tr></thead>
        <tbody>${apps.map((a) => `<tr><td>${esc(a.name)}${a.early_flag ? ' <span class="pill blue">early</span>' : ""}</td><td class="num">${a.servers}</td><td class="num">${fmtGB(a.gb)}</td></tr>`).join("")}</tbody></table></div></div>
      <div class="card"><h2>Preview</h2><p class="sub">First rows after cleaning &amp; normalization</p>
        <div class="table-wrap" style="max-height:300px"><table class="t"><thead><tr><th>Server</th><th>Host</th><th>App</th><th>OS</th><th>vCPU</th><th>GB</th></tr></thead>
        <tbody>${d.preview.map((r) => `<tr><td>${esc(r.Server_ID)}</td><td>${esc(r.Hostname)}</td><td>${esc(r.App_Name)}</td><td>${esc(r.OS_Version)}</td>
          <td class="num">${fmtN(r.Allocated_vCPU)}</td><td class="num">${fmtN(r.Transfer_GB)}</td></tr>`).join("")}</tbody></table></div></div>
    </div>
    <div class="row" style="margin-top:16px"><span class="spacer"></span>
      <button class="btn btn-primary" data-go="constraints">Continue → describe constraints</button></div>`;
}

const kpi = (v, l, c, d = "") => `<div class="kpi" style="--c:${c}"><div class="v">${v}</div><div class="l">${l}</div>${d ? `<div class="d">${d}</div>` : ""}</div>`;

// ============================================================================ 2. constraints
function defaultForm() {
  const d = S.meta?.defaults || {};
  return { max_transfer_gb: d.max_transfer_gb ?? 3000, target_cloud: "AWS", early_app_names: [], early_server_ids: [],
    honor_early_migration_flags: true, pilot_wave: false, pilot_max_servers: d.pilot_max_servers ?? 5,
    pilot_max_gb: d.pilot_max_gb ?? 1500, source_request: "", notes: "" };
}

function examplePrompts() {
  const names = (S.ds?.applications || []).map((a) => a.name);
  const has = (n) => names.find((x) => x.toLowerCase().includes(n));
  const a1 = has("crm") || names[0] || "CRM", a2 = has("pay") || names[1] || a1, a3 = has("erp");
  const ex = [`Keep each wave under 3 TB, move ${a1} and ${a2} early, and start with a small low-risk pilot wave.`,
    `Plan for AWS with a 2.5 TB per-wave limit; ${a2} must go first.`];
  if (a3) ex.push("Move ERP early.");
  else ex.push("Ignore the CSV early flags and keep waves under 4 TB.");
  return ex;
}

function viewConstraints() {
  if (!S.form) S.form = defaultForm();
  const llm = !!S.model;
  $("#view").innerHTML = `
    ${head(2, "Tell the Constraint Agent what you need", `Write it the way you would to a colleague. The agent looks names up in the
      data, asks when something is ambiguous, and proposes a configuration. <b>Nothing runs until you confirm.</b>`, modelSelect())}
    <div class="grid g-chat">
      <div class="card chat">
        <div class="msgs" id="msgs"></div>
        <div class="chips" id="examples" style="margin-bottom:8px">${llm ? examplePrompts().map((p) => `<button class="chip" data-ex="${esc(p)}">${esc(p)}</button>`).join("") : ""}</div>
        <form class="composer" id="composer">
          <textarea class="in" id="prompt" placeholder="${llm ? "e.g. Keep waves under 3 TB and move CRM early…" : "No LLM configured: use the form →"}" ${llm ? "" : "disabled"}></textarea>
          <button class="btn btn-primary" id="send" ${llm ? "" : "disabled"}>Send</button>
        </form>
      </div>
      <div class="card" id="cfg-card"></div>
    </div>`;
  renderMsgs(); renderCfg();
  $("#composer").onsubmit = (e) => { e.preventDefault(); sendChat($("#prompt").value); };
  $("#prompt").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat($("#prompt").value); } };
  $$("[data-ex]").forEach((b) => (b.onclick = () => sendChat(b.dataset.ex)));
  bindModelSelect();
}

function modelSelect() {
  const models = S.meta?.models || [];
  if (!models.length) return `<span class="pill orange">Rule-only mode (no LLM configured)</span>`;
  return `<label class="small muted">Agent model&nbsp;<select class="in" id="model-sel" style="width:auto;display:inline-block">
    ${models.map((m) => `<option value="${esc(m.spec)}" ${m.spec === S.model ? "selected" : ""}>${esc(m.provider)} · ${esc(m.model)}</option>`).join("")}
  </select></label>`;
}
function bindModelSelect() {
  const sel = $("#model-sel");
  if (sel) sel.onchange = () => { S.model = sel.value; $("#model-badge").textContent = modelName(S.model); S.chat.sid = null; toast("Model: " + modelName(S.model)); };
}

function renderMsgs() {
  const box = $("#msgs");
  if (!box) return;
  const intro = `<div class="msg bot"><span class="who">CONSTRAINT AGENT</span>Hi! Tell me your migration constraints: a per-wave
transfer limit, applications or servers that must move early, whether to start with a pilot wave, or the target cloud.</div>`;
  box.innerHTML = intro + S.chat.msgs.map((m) => m.role === "sys" ? `<div class="msg sys">${esc(m.content)}</div>`
    : `<div class="msg ${m.role === "user" ? "user" : "bot"}"><span class="who">${m.role === "user" ? "YOU" : "CONSTRAINT AGENT"}</span>${md(m.content)}</div>`).join("")
    + (S.chat.busy ? `<div class="msg bot"><span class="who">CONSTRAINT AGENT</span><span class="typing"><i></i><i></i><i></i></span> grounding your request in the data…</div>` : "");
  box.scrollTop = box.scrollHeight;
}

async function sendChat(text) {
  text = (text || "").trim();
  if (!text || S.chat.busy) return;
  S.chat.msgs.push({ role: "user", content: text });
  S.chat.busy = true; renderMsgs();
  const p = $("#prompt"); if (p) p.value = "";
  $("#send") && ($("#send").disabled = true);
  try {
    const r = await api("chat", { method: "POST", body: { message: text, session_id: S.chat.sid, dataset_id: S.dsId, model: S.model } });
    S.chat.sid = r.session_id;
    S.chat.msgs.push({ role: "bot", content: r.reply });
    if (r.proposed) {
      S.form = { ...defaultForm(), ...r.proposed }; S.warnings = r.warnings || []; S.confirmed = null;
      S.chat.msgs.push({ role: "sys", content: "Proposal loaded into the form → review it and confirm." });
    }
  } catch (e) {
    S.chat.msgs.push({ role: "sys", content: "Error: " + e.message });
  }
  S.chat.busy = false;
  if (S.view === "constraints") { renderMsgs(); renderCfg(); $("#send") && ($("#send").disabled = false); }
  renderNav();
}

function renderCfg() {
  const f = S.form, d = S.ds;
  const apps = d.applications.map((a) => a.name).sort();
  const box = $("#cfg-card");
  box.innerHTML = `<h2>Configuration</h2><p class="sub">${S.chat.sid && f.source_request ? "Proposed by the agent: edit anything before confirming." : "Fill in directly or let the agent propose it."}</p>
    <label class="f">Wave limit (GB transferred per wave)</label>
    <input class="in" type="number" id="f-gb" min="100" step="100" value="${f.max_transfer_gb}">
    <label class="f">Target cloud</label>
    <select class="in" id="f-cloud"><option ${f.target_cloud === "AWS" ? "selected" : ""}>AWS</option><option ${f.target_cloud === "AZURE" ? "selected" : ""}>AZURE</option></select>
    <label class="f">Move these applications early <span class="muted">(${f.early_app_names.length} selected)</span></label>
    <input class="in" id="f-appq" placeholder="Filter applications…" style="margin-bottom:6px">
    <div class="pick" id="f-apps">${apps.map((a) => `<label data-name="${esc(a.toLowerCase())}"><input type="checkbox" value="${esc(a)}" ${f.early_app_names.includes(a) ? "checked" : ""}>${esc(a)}</label>`).join("")}</div>
    ${f.early_server_ids.length ? `<label class="f">…and these servers</label><div class="chips">${f.early_server_ids.map((s) => `<span class="pill blue">${esc(s)}</span>`).join("")}</div>` : ""}
    <label class="check"><input type="checkbox" id="f-honor" ${f.honor_early_migration_flags ? "checked" : ""}>Honor <code>Early_Migration_Requested</code> flags from the CSV</label>
    <label class="check"><input type="checkbox" id="f-pilot" ${f.pilot_wave ? "checked" : ""}>Start with a small low-risk pilot wave (≤ ${f.pilot_max_servers} servers)</label>
    ${(S.warnings || []).map((w) => `<div class="warnbox">${esc(w)}</div>`).join("")}
    ${f.notes ? `<div class="infobox" style="margin-top:8px">Agent notes: ${esc(f.notes)}</div>` : ""}
    <div class="row" style="margin-top:16px">
      ${S.confirmed ? `<span class="pill good">Confirmed</span>` : ""}<span class="spacer"></span>
      <button class="btn btn-primary" id="f-confirm">Confirm configuration</button></div>`;
  $("#f-appq").oninput = (e) => { const q = e.target.value.toLowerCase(); $$("#f-apps label").forEach((l) => (l.style.display = l.dataset.name.includes(q) ? "" : "none")); };
  $("#f-confirm").onclick = () => {
    const gb = Number($("#f-gb").value);
    if (!(gb > 0)) { toast("Enter a positive wave limit", true); return; }
    S.form = { ...f, max_transfer_gb: gb, target_cloud: $("#f-cloud").value,
      early_app_names: $$("#f-apps input:checked").map((i) => i.value),
      honor_early_migration_flags: $("#f-honor").checked, pilot_wave: $("#f-pilot").checked,
      source_request: f.source_request || "web form" };
    S.confirmed = { ...S.form }; renderNav(); toast("Configuration confirmed"); go("run");
  };
}

// ============================================================================ 3. run & review
function viewRun() {
  const c = S.confirmed;
  const running = S.run && S.run.status === "running";
  $("#view").innerHTML = `
    ${head(3, "Run the agents", `A LangGraph supervisor runs each step. The <b>validation gate</b> sends problems to the Repair Agent
      or to you, and only a plan that passes is exported.`, S.runId ? "" : modelSelect())}
    <div class="grid g2">
      <div class="card"><h2>Confirmed configuration</h2>
        <dl class="kv" style="margin-top:8px"><dt>Inventory</dt><dd>${esc(S.ds.label)} (${S.ds.servers} servers)</dd>
          <dt>Wave limit</dt><dd>${fmtN(c.max_transfer_gb)} GB</dd><dt>Target</dt><dd>${esc(c.target_cloud)}</dd>
          <dt>Early apps</dt><dd>${c.early_app_names.length ? c.early_app_names.map(esc).join(", ") : "—"}</dd>
          <dt>CSV flags</dt><dd>${c.honor_early_migration_flags ? "honored" : "ignored"}</dd>
          <dt>Pilot wave</dt><dd>${c.pilot_wave ? "yes" : "no"}</dd></dl>
        <hr style="border:0;border-top:1px solid var(--line);margin:14px 0">
        <h2 style="font-size:15px">Options</h2>
        <label class="check"><input type="checkbox" id="o-llm" ${S.model ? "checked" : "disabled"}>Use LLM agents <span class="muted">(off = deterministic fallbacks only)</span></label>
        <label class="check"><input type="checkbox" id="o-repair" checked>Repair Agent fixes undersized servers</label>
        <label class="check"><input type="checkbox" id="o-explain" checked>Fact-checked explanations for every wave</label>
        <label class="check"><input type="checkbox" id="o-same" checked>Allow dependent servers in the same wave</label>
        <div class="row" style="margin-top:16px">
          <button class="btn btn-primary" id="start" ${running ? "disabled" : ""}>${running ? '<span class="spin"></span> Running…' : S.runId ? "Run again" : "Run planner"}</button>
          <button class="btn" data-go="constraints">Edit constraints</button></div>
      </div>
      <div class="card"><div class="row"><h2>Progress</h2><span class="spacer"></span><span id="run-meta" class="small muted"></span></div>
        <div class="progressbar"><i id="pbar"></i></div>
        <ul class="timeline" id="timeline"><li><span></span><span class="muted">Not started yet.</span><span></span></li></ul></div>
    </div>
    <div id="review" style="margin-top:16px"></div><div id="run-done" style="margin-top:16px"></div>`;
  bindModelSelect();
  $("#start").onclick = startRun;
  renderRunState();
}

async function startRun() {
  const btn = $("#start"); btn.disabled = true; btn.innerHTML = '<span class="spin"></span> Starting…';
  const options = { use_llm: $("#o-llm").checked, repair: $("#o-repair").checked, explain: $("#o-explain").checked,
    same_wave: $("#o-same").checked };
  try {
    const r = await api("runs", { method: "POST", body: { dataset_id: S.dsId, config: S.confirmed, options, model: S.model,
      chat_session_id: S.chat.sid } });
    Object.assign(S, { runId: r.run_id, run: { status: "running" }, events: [], plan: null, trace: null, qa: [] });
    renderNav(); viewRun(); startPoll();
  } catch (e) { toast(e.message, true); btn.disabled = false; btn.textContent = "Run planner"; }
}

function startPoll() {
  stopPoll();
  const tick = async () => {
    if (!S.runId) return;
    try {
      const r = await api(`runs/${S.runId}?since=${S.events.length}`);
      S.events.push(...r.events); S.run = r;
      if (S.view === "run") renderRunState();
      if (r.status === "running") { S.poll = setTimeout(tick, 1200); return; }
      if (r.status === "done") await loadResults();
      if (r.status === "error") toast("Run failed: " + r.error, true);
      if (S.view === "run") viewRun();
      renderNav();
    } catch (e) { toast(e.message, true); S.poll = setTimeout(tick, 3000); }
  };
  tick();
}
function stopPoll() { clearTimeout(S.poll); S.poll = null; }

async function loadResults() {
  try {
    [S.plan, S.trace] = await Promise.all([api(`runs/${S.runId}/plan`), api(`runs/${S.runId}/trace`)]);
    toast(S.plan.summary?.passed ? "Plan passed validation" : "Run finished: plan blocked");
  } catch (e) { toast(e.message, true); }
}

const NODE_KIND = { repair: "llm", draft_review: "llm", explain: "llm", human_review: "human" };
const EXPECTED_STEPS = 13;

function renderRunState() {
  const tl = $("#timeline");
  if (!tl || !S.runId) return;
  const r = S.run || {};
  $("#run-meta").textContent = `${S.runId}${r.elapsed_sec ? " · " + fmtN(r.elapsed_sec, 0) + " s" : ""}${r.model ? " · " + modelName(r.model) : " · rules"}`;
  const done = r.status === "done";
  $("#pbar").style.width = (done ? 100 : Math.min(95, (S.events.length / EXPECTED_STEPS) * 100)) + "%";
  const items = S.events.map((ev) => {
    const kind = ev.status === "waiting" ? "human" : NODE_KIND[ev.node] || "ok";
    const icon = ev.status === "waiting" ? "⏸" : "✓";
    return `<li><span class="dot ${kind}">${icon}</span><span><b>${esc(ev.label)}</b><div class="p">${esc(ev.progress)}</div></span>
      <span class="pill ${kind === "llm" ? "blue" : kind === "human" ? "orange" : ""}">${kind === "llm" ? "AI agent" : kind === "human" ? "you" : "tool"}</span></li>`;
  });
  if (r.status === "running") items.push(`<li><span class="dot run">•</span><span><b>Working…</b><div class="p">next step in progress</div></span><span></span></li>`);
  if (r.status === "error") items.push(`<li><span class="dot err">!</span><span><b>Error</b><div class="p">${esc(r.error)}</div></span><span></span></li>`);
  tl.innerHTML = items.join("") || `<li><span class="dot run">•</span><span><b>Starting…</b></span><span></span></li>`;
  renderReview(); renderDone();
}

function renderReview() {
  const box = $("#review");
  if (!box) return;
  const rv = S.run?.status === "review" ? S.run.review : null;
  if (!rv) { box.innerHTML = ""; return; }
  box.innerHTML = `<div class="card"><h2>Your review · ${rv.items.length} item${rv.items.length > 1 ? "s" : ""}</h2>
    <p class="sub">Code decided which issues need a person and which actions are allowed; the Review Agent drafted a summary and a
      recommendation. <b>You decide.</b></p>
    ${rv.items.map((it) => `<div class="review-item" data-item="${esc(it.id)}">
      <h4>${esc(it.title)}</h4><p>${md(it.summary || "")}</p>
      ${it.suggestion ? `<p><b>Suggestion:</b> ${md(it.suggestion)} <span class="muted small">(drafted by ${esc(it.drafted_by || "agent")})</span></p>` : ""}
      <div class="seg">${it.allowed_actions.map((a) => `<label><input type="radio" name="d-${esc(it.id)}" value="${esc(a)}" ${a === it.recommended_action ? "checked" : ""}><span>${esc(a)}${a === it.recommended_action ? " (recommended)" : ""}</span></label>`).join("")}</div>
      <input class="in" placeholder="Comment (optional)" data-comment style="margin-top:8px"></div>`).join("")}
    <div class="row"><span class="small muted">The agent's recommendation is preselected.</span><span class="spacer"></span>
      <button class="btn" id="accept-all">Accept all recommendations</button>
      <button class="btn btn-primary" id="submit-review">Submit decisions</button></div></div>`;
  const submit = async () => {
    const decisions = {};
    $$("[data-item]").forEach((el) => {
      const sel = $("input[type=radio]:checked", el);
      decisions[el.dataset.item] = { action: sel ? sel.value : "", comment: $("[data-comment]", el).value };
    });
    $("#submit-review").disabled = true;
    try { await api(`runs/${S.runId}/review`, { method: "POST", body: { decisions } }); S.run.status = "running"; S.run.review = null; renderRunState(); startPoll(); }
    catch (e) { toast(e.message, true); $("#submit-review").disabled = false; }
  };
  $("#submit-review").onclick = submit;
  $("#accept-all").onclick = () => { rv.items.forEach((it) => { const r = $(`[data-item="${CSS.escape(it.id)}"] input[value="${CSS.escape(it.recommended_action)}"]`); if (r) r.checked = true; }); submit(); };
}

function renderDone() {
  const box = $("#run-done");
  if (!box) return;
  const sm = S.run?.summary;
  if (S.run?.status !== "done" || !sm) { box.innerHTML = ""; return; }
  const m = sm.metrics, f = sm.finops || {};
  box.innerHTML = `<div class="card" style="border-left:6px solid ${sm.passed ? C.good : C.critical}">
    <div class="row"><h2>${sm.passed ? "Plan passed validation" : "Plan blocked"}</h2><span class="spacer"></span>
      <button class="btn btn-primary" id="open-plan">Open the plan →</button></div>
    <p class="sub">${esc(sm.stop_reason || "")}</p>
    <div class="kpis" style="margin:8px 0 0">
      ${kpi(m.wave_count, "waves", C.blue)}${kpi(`${m.dependency_edges - m.cross_wave_edges}/${m.dependency_edges}`, "dependencies kept together", C.orange)}
      ${kpi(pct(m.early_satisfied_pct), "early requests on time", C.aqua)}${kpi(fmtUSD(f.total_aws_monthly), "est. AWS / month", C.violet,
        f.total_savings_monthly ? `saves ${fmtUSD(f.total_savings_monthly)}/mo` : "")}
    </div></div>`;
  // The card can appear a moment before the plan has loaded; load it first instead of ignoring the click.
  $("#open-plan").onclick = async () => { if (!S.plan) await loadResults(); go("plan"); };
}

// ============================================================================ 4. plan
function viewPlan() {
  const P = S.plan, m = P.summary.metrics, f = P.summary.finops || {};
  const kept = m.dependency_edges - m.cross_wave_edges;
  $("#view").innerHTML = `
    ${head(4, "Migration plan", `${esc(S.ds.label)} · ${fmtN(S.ds.servers)} servers → ${m.wave_count} waves · limit
      ${fmtN(P.limit_gb)} GB per wave · engine ${esc(P.summary.engine || "")}`,
      `<div class="row">${P.approved ? `<span class="pill good">Approved ${esc(P.approved.at)}</span>` :
        `<button class="btn btn-good" id="approve" ${P.summary.passed ? "" : "disabled"}>Approve plan</button>`}</div>`)}
    <div class="kpis">
      ${kpi(m.wave_count, "waves", C.blue)}
      ${kpi(`${kept}/${m.dependency_edges}`, "dependencies kept in one wave", C.orange)}
      ${kpi(pct(m.utilization_pct), "average wave utilization", C.aqua)}
      ${kpi(pct(m.early_satisfied_pct), "early requests on time", C.violet)}
      ${kpi(fmtUSD(f.total_aws_monthly), "est. AWS compute / month", C.blue, f.total_current_monthly ? `was ${fmtUSD(f.total_current_monthly)}` : "")}
      ${kpi(P.summary.passed ? "Passed" : "Blocked", `validation · ${m.undersized} undersized`, P.summary.passed ? C.good : C.critical)}
    </div>
    <div class="card"><div class="row"><h2>Transfer volume per wave</h2><span class="spacer"></span>
      <div class="legend"><span><i style="background:${C.blue}"></i>within limit</span><span><i style="background:${C.critical}"></i>over limit · indivisible group, approved</span>
      <span><i style="background:none;border-top:2px dashed ${C.ink};height:0;border-radius:0;vertical-align:4px"></i>${fmtN(P.limit_gb)} GB limit</span></div></div>
      <div id="wave-chart"></div></div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card"><h2>Why each wave looks the way it does</h2><p class="sub">Written by the Wave Explainer, numbers and names fact-checked against the plan</p>
        <div class="waves">${P.waves.map((w) => `<details class="wave ${w.over_limit ? "over" : ""}">
          <summary><span class="w">Wave ${w.wave}</span><span class="mid"><span class="apps">${w.apps.map(esc).join(", ")}</span>
            <div class="bar"><i style="width:${Math.min(100, (w.gb / P.limit_gb) * 100)}%"></i></div></span>
            <span class="small">${w.servers} srv · ${fmtGB(w.gb)} ${w.pilot ? '<span class="pill violet">pilot</span>' : ""}${w.early ? ' <span class="pill blue">early</span>' : ""}${w.over_limit ? ' <span class="pill bad">over limit</span>' : ""}</span></summary>
          <div class="body">${md(w.explanation || "No explanation (explanations were turned off).")}
            <div class="small muted" style="margin-top:6px">${w.high_risk} high-risk server(s) · est. ${fmtUSD(w.aws_monthly)}/month · source: ${esc(w.explanation_source || "—")}</div></div>
        </details>`).join("")}</div></div>
      <div class="card"><h2>Cost &amp; risk</h2><p class="sub">${esc(f.disclaimer || "")}</p>
        <div id="risk-chart"></div>
        <div class="downloads">Download: <a href="${fileUrl("plan.csv")}">plan.csv</a> · <a href="${fileUrl("explanations.md")}">explanations.md</a>
          · <a href="${fileUrl("run_log.json")}">run_log.json</a> · <a href="${fileUrl("validation_report.json")}">validation_report.json</a></div></div>
    </div>
    <div class="card" style="margin-top:16px"><div class="row"><h2>Server plan</h2><span class="spacer"></span>
      <input class="in" id="t-q" placeholder="Search host, app, OS…" style="width:220px" value="${esc(S.table.q)}">
      <select class="in" id="t-wave" style="width:auto"><option value="">All waves</option>${P.waves.map((w) => `<option ${String(w.wave) === S.table.wave ? "selected" : ""}>${w.wave}</option>`).join("")}</select>
      <select class="in" id="t-risk" style="width:auto"><option value="">All risk</option>${["High", "Medium", "Low"].map((r) => `<option ${r === S.table.risk ? "selected" : ""}>${r}</option>`).join("")}</select></div>
      <div class="table-wrap" style="margin-top:10px" id="t-wrap"></div><div class="small muted" id="t-count" style="margin-top:6px"></div></div>`;
  drawWaveChart(); drawRiskChart(); renderTable();
  $("#t-q").oninput = (e) => { S.table.q = e.target.value; renderTable(); };
  $("#t-wave").onchange = (e) => { S.table.wave = e.target.value; renderTable(); };
  $("#t-risk").onchange = (e) => { S.table.risk = e.target.value; renderTable(); };
  const ap = $("#approve");
  if (ap) ap.onclick = async () => { try { S.plan.approved = await api(`runs/${S.runId}/approve`, { method: "POST" }); toast("Plan approved and logged"); viewPlan(); } catch (e) { toast(e.message, true); } };
}

const fileUrl = (n) => `api/runs/${encodeURIComponent(S.runId)}/files/${n}${S.code ? "?code=" + encodeURIComponent(S.code) : ""}`;

function barPath(x, y, w, h, r = 4) {
  if (h <= 0) return "";
  r = Math.min(r, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

function drawWaveChart() {
  const P = S.plan, el = $("#wave-chart");
  const W = Math.max(320, el.clientWidth || 800), H = 280, l = 54, r = 8, t = 26, b = 34;
  const pw = W - l - r, ph = H - t - b, n = P.waves.length;
  const maxGb = Math.max(...P.waves.map((w) => w.gb), P.limit_gb);
  const cap = maxGb > P.limit_gb * 2.5 ? P.limit_gb * 2 : maxGb * 1.08;
  const slot = pw / n, bw = Math.max(4, Math.min(42, slot - Math.max(2, slot * 0.25)));
  const y = (v) => t + ph * (1 - Math.min(v, cap) / cap);
  const ticks = 4;
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Transfer volume per wave">`;
  for (let i = 0; i <= ticks; i++) {
    const v = (cap / ticks) * i, yy = y(v);
    s += `<line x1="${l}" x2="${W - r}" y1="${yy}" y2="${yy}" stroke="${C.grid}" stroke-width="${i ? 1 : 1.5}"/>
      <text x="${l - 8}" y="${yy + 4}" text-anchor="end" font-size="11" fill="${C.ink3}">${fmtGB(v)}</text>`;
  }
  P.waves.forEach((w, i) => {
    const x = l + i * slot + (slot - bw) / 2, yy = y(w.gb), h = t + ph - yy;
    const tip = `<b>Wave ${w.wave}</b><br>${w.servers} servers · ${fmtGB(w.gb)}<br>${esc(w.apps.slice(0, 5).join(", "))}${w.apps.length > 5 ? "…" : ""}${w.over_limit ? "<br>over limit: indivisible group (approved)" : ""}`;
    s += `<rect x="${l + i * slot}" y="${t}" width="${slot}" height="${ph}" fill="transparent" data-tip="${esc(tip)}"/>`;
    s += `<path d="${barPath(x, yy, bw, h)}" fill="${w.over_limit ? C.critical : C.blue}" pointer-events="none"/>`;
    if (w.gb > cap) s += `<text x="${x + bw / 2}" y="${yy - 6}" text-anchor="middle" font-size="11" font-weight="700" fill="${C.ink}">${fmtGB(w.gb)} ↑</text>
      <path d="M${x - 2},${yy + 16} l${bw / 2 + 2},-6 l${bw / 2 + 2},6" stroke="#fff" stroke-width="4" fill="none"/>`;
    if (n <= 40 || i % Math.ceil(n / 40) === 0) s += `<text x="${l + i * slot + slot / 2}" y="${H - 14}" text-anchor="middle" font-size="11" fill="${C.ink2}">${w.wave}</text>`;
  });
  const ly = y(P.limit_gb);
  s += `<line x1="${l}" x2="${W - r}" y1="${ly}" y2="${ly}" stroke="${C.ink}" stroke-width="1.5" stroke-dasharray="6 5" pointer-events="none"/>`;
  s += `<text x="${l}" y="${H - 1}" font-size="11" fill="${C.ink3}">wave →</text></svg>`;
  el.innerHTML = s;
}

function drawRiskChart() {
  const P = S.plan, el = $("#risk-chart");
  const counts = { High: 0, Medium: 0, Low: 0 };
  P.servers.forEach((s) => { if (s.Wave_ID != null && counts[s.Risk_Level] != null) counts[s.Risk_Level]++; });
  const total = counts.High + counts.Medium + counts.Low || 1;
  const f = P.summary.finops || {};
  const rows = [["High risk", counts.High, C.critical], ["Medium risk", counts.Medium, C.warn], ["Low risk", counts.Low, C.good]];
  let html = `<div class="small muted" style="margin-bottom:6px">Servers by risk level (weighted score: OS end-of-life, compliance, inbound dependencies, cycles, data size, gaps)</div>`;
  html += rows.map(([l, n, c]) => `<div class="row" style="gap:8px;margin:5px 0" data-tip="${esc(l)}: ${n} servers"><span style="width:96px" class="small">${l}</span>
    <span style="flex:1;background:${C.grid};border-radius:99px;height:12px;overflow:hidden"><i style="display:block;height:100%;width:${(n / total) * 100}%;background:${c}"></i></span>
    <b class="small" style="width:34px;text-align:right">${n}</b></div>`).join("");
  if (f.total_current_monthly) {
    const a = f.total_aws_monthly / f.total_current_monthly;
    html += `<div class="small muted" style="margin:14px 0 6px">Monthly compute cost (estimate)</div>
    <div class="row" style="gap:8px;margin:5px 0"><span style="width:96px" class="small">Today</span><span style="flex:1;height:12px;background:${C.ink3};border-radius:99px"></span><b class="small">${fmtUSD(f.total_current_monthly)}</b></div>
    <div class="row" style="gap:8px;margin:5px 0"><span style="width:96px" class="small">AWS (plan)</span><span style="flex:1"><i style="display:block;height:12px;width:${a * 100}%;background:${C.blue};border-radius:99px"></i></span><b class="small">${fmtUSD(f.total_aws_monthly)}</b></div>`;
  }
  el.innerHTML = html;
}

const TCOLS = [["Wave_ID", "Wave", 1], ["Hostname", "Host"], ["App_Name", "Application"], ["OS_Version", "OS"], ["Target_Size", "AWS size"],
  ["AWS_Monthly_Cost", "$/month", 1], ["Risk_Level", "Risk"], ["Transfer_GB", "GB", 1], ["Inbound_Degree", "Callers", 1]];
function renderTable() {
  const T = S.table, q = T.q.toLowerCase();
  let rows = S.plan.servers.filter((s) => s.Wave_ID != null);
  if (T.wave !== "") rows = rows.filter((s) => String(s.Wave_ID) === T.wave);
  if (T.risk) rows = rows.filter((s) => s.Risk_Level === T.risk);
  if (q) rows = rows.filter((s) => [s.Hostname, s.App_Name, s.OS_Version, s.Server_ID, s.Target_Size].join(" ").toLowerCase().includes(q));
  rows.sort((a, b) => { const x = a[T.sort], y = b[T.sort]; return (x > y ? 1 : x < y ? -1 : 0) * T.dir; });
  $("#t-wrap").innerHTML = `<table class="t"><thead><tr>${TCOLS.map(([k, l]) => `<th data-sort="${k}">${l}${T.sort === k ? (T.dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead>
    <tbody>${rows.slice(0, 600).map((s) => `<tr>
      <td class="num">${s.Wave_ID}${s.Pilot ? " ·P" : ""}</td>
      <td data-tip="${esc(s.Server_ID)}${s.License_Note ? "<br>" + esc(s.License_Note) : ""}">${esc(s.Hostname)}</td><td>${esc(s.App_Name)}</td><td>${esc(s.OS_Version)}</td>
      <td>${esc(s.Target_Size)}${s.Size_Source && !/matrix/i.test(s.Size_Source) ? ` <span class="pill blue" data-tip="resized by ${esc(s.Size_Source)}: the sizing matrix picked an instance too small for this server">fixed by agent</span>` : ""}</td>
      <td class="num">${fmtN(s.AWS_Monthly_Cost)}</td>
      <td class="risk-${esc(s.Risk_Level)}" data-tip="${esc(s.Risk_Explanation || (s.Risk_Factor_Codes || []).join(", "))}">${esc(s.Risk_Level)}</td>
      <td class="num">${fmtN(s.Transfer_GB)}</td><td class="num">${fmtN(s.Inbound_Degree)}</td></tr>`).join("")}</tbody></table>`;
  $("#t-count").textContent = `${rows.length} servers${rows.length > 600 ? " (first 600 shown)" : ""} · hover a risk level for the explanation`;
  $$("#t-wrap th").forEach((th) => (th.onclick = () => { const k = th.dataset.sort; T.dir = T.sort === k ? -T.dir : 1; T.sort = k; renderTable(); }));
}

// ============================================================================ 5. dependency map
function viewGraph() {
  const P = S.plan;
  const servers = P.servers.filter((s) => s.Wave_ID != null);
  const byId = Object.fromEntries(servers.map((s) => [s.Server_ID, s]));
  const apps = [...new Set(servers.map((s) => s.App_Name))].sort();
  if (!S.graphApps) {
    const split = new Set();
    P.edges.forEach((e) => { const a = byId[e.src], b = byId[e.dst]; if (a && b && a.Wave_ID !== b.Wave_ID) { split.add(a.App_Name); split.add(b.App_Name); } });
    S.graphApps = servers.length <= 120 ? apps : [...split].slice(0, 10);
    if (!S.graphApps.length) S.graphApps = apps.slice(0, 10);
  }
  $("#view").innerHTML = `
    ${head(5, "Dependency map", `Columns are waves. Gray links stay inside a wave; <b style="color:${C.orange}">orange</b> links are
      dependencies split across waves (caller → callee: a caller never moves before what it calls). Hover a server for details.`)}
    <div class="card"><div class="row"><b class="small">Applications shown (${S.graphApps.length}/${apps.length})</b><span class="spacer"></span>
      <button class="btn btn-sm" id="g-all">All</button><button class="btn btn-sm" id="g-none">None</button></div>
      <div class="chips" style="margin-top:8px;max-height:110px;overflow-y:auto">${apps.map((a) => `<button class="chip" data-app="${esc(a)}" style="${S.graphApps.includes(a) ? `border-color:${C.blue};color:${C.blue};background:${C.soft}` : ""}">${esc(a)}</button>`).join("")}</div>
      <div class="legend" style="margin-top:10px"><span><i style="background:${C.critical};border-radius:50%"></i>high risk</span><span><i style="background:${C.warn};border-radius:50%"></i>medium</span>
        <span><i style="background:${C.good};border-radius:50%"></i>low</span><span><i style="background:${C.orange};height:3px;vertical-align:4px"></i>split dependency</span></div>
      <div id="graph" style="overflow:auto;margin-top:6px;border:1px solid var(--line);border-radius:12px;max-height:70vh"></div></div>`;
  $$("[data-app]").forEach((b) => (b.onclick = () => { const a = b.dataset.app; S.graphApps = S.graphApps.includes(a) ? S.graphApps.filter((x) => x !== a) : [...S.graphApps, a]; viewGraph(); }));
  $("#g-all").onclick = () => { S.graphApps = apps; viewGraph(); };
  $("#g-none").onclick = () => { S.graphApps = []; viewGraph(); };
  drawGraph(servers, byId);
}

function drawGraph(servers, byId) {
  const P = S.plan, show = new Set(S.graphApps);
  let nodes = servers.filter((s) => show.has(s.App_Name));
  const ids = new Set(nodes.map((s) => s.Server_ID));
  P.edges.forEach((e) => { if (ids.has(e.src) && byId[e.dst] && !ids.has(e.dst)) { ids.add(e.dst); nodes.push(byId[e.dst]); } });
  if (!nodes.length) { $("#graph").innerHTML = `<div class="empty">Pick at least one application.</div>`; return; }
  if (nodes.length > 400) { $("#graph").innerHTML = `<div class="empty">Too many servers to draw clearly (${nodes.length}); pick fewer applications.</div>`; return; }
  const waves = [...new Set(nodes.map((s) => s.Wave_ID))].sort((a, b) => a - b);
  const colW = 170, rowH = 30, top = 44, left = 20;
  const pos = {};
  let maxRows = 0;
  waves.forEach((w, ci) => {
    const col = nodes.filter((s) => s.Wave_ID === w).sort((a, b) => (a.App_Name + a.Hostname).localeCompare(b.App_Name + b.Hostname));
    maxRows = Math.max(maxRows, col.length);
    col.forEach((s, ri) => (pos[s.Server_ID] = { x: left + ci * colW + 18, y: top + ri * rowH + 14 }));
  });
  const W = left * 2 + waves.length * colW, H = top + maxRows * rowH + 20;
  const riskC = { High: C.critical, Medium: C.warn, Low: C.good };
  let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="display:block" role="img" aria-label="Dependency map by wave">`;
  waves.forEach((w, ci) => {
    s += `<rect x="${left + ci * colW + 4}" y="6" width="${colW - 12}" height="${H - 12}" rx="10" fill="${ci % 2 ? "#fafbfd" : "#f3f5fa"}"/>
      <text x="${left + ci * colW + 14}" y="28" font-size="13" font-weight="700" fill="${C.ink}">Wave ${w}</text>`;
  });
  P.edges.forEach((e) => {
    const a = pos[e.src], b = pos[e.dst];
    if (!a || !b) return;
    const cut = byId[e.src].Wave_ID !== byId[e.dst].Wave_ID;
    const mx = (a.x + b.x) / 2;
    const d = a.x === b.x ? `M${a.x},${a.y} C${a.x - 40},${a.y} ${b.x - 40},${b.y} ${b.x},${b.y}` : `M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}`;
    s += `<path d="${d}" fill="none" stroke="${cut ? C.orange : "#b8bccb"}" stroke-width="${cut ? 1.8 : 1.2}" opacity="${cut ? .9 : .7}" data-edge="${esc(e.src)}|${esc(e.dst)}"/>`;
  });
  Object.entries(pos).forEach(([id, p]) => {
    const n = byId[id];
    const tip = `<b>${esc(n.Hostname)}</b> (${esc(id)})<br>${esc(n.App_Name)} · wave ${n.Wave_ID}<br>${esc(n.OS_Version)} → ${esc(n.Target_Size)}<br>risk ${esc(n.Risk_Level)} · ${fmtGB(n.Transfer_GB)}`;
    s += `<g data-tip="${esc(tip)}" data-node="${esc(id)}" style="cursor:default"><circle cx="${p.x}" cy="${p.y}" r="7" fill="${riskC[n.Risk_Level] || C.ink3}" stroke="#fff" stroke-width="2"/>
      <text x="${p.x + 12}" y="${p.y + 4}" font-size="11.5" fill="${C.ink}" paint-order="stroke" stroke="#f7f8fc" stroke-width="4" stroke-linejoin="round">${esc(String(n.Hostname).slice(0, 18))}</text></g>`;
  });
  $("#graph").innerHTML = s + "</svg>";
  $$("#graph [data-node]").forEach((g) => {
    g.onmouseenter = () => $$("#graph [data-edge]").forEach((p) => { const [a, b] = p.dataset.edge.split("|"); const on = a === g.dataset.node || b === g.dataset.node; p.style.opacity = on ? 1 : .12; p.style.strokeWidth = on ? 2.6 : ""; });
    g.onmouseleave = () => $$("#graph [data-edge]").forEach((p) => { p.style.opacity = ""; p.style.strokeWidth = ""; });
  });
}

// ============================================================================ 6. ask the plan
function viewAsk() {
  const host = S.plan.servers.find((s) => (s.Inbound_Degree || 0) > 1) || S.plan.servers[0];
  const ex = [`Which servers depend on ${host.Hostname}?`, "Which high-risk servers are in wave 1?", "How many servers are in wave 0?",
    "Which applications have servers with an end-of-life OS?", "What is the total AWS monthly cost of wave 2?"];
  $("#view").innerHTML = `
    ${head(6, "Ask the plan", `The Q&amp;A agent writes a <b>read-only</b> query (Cypher on Neo4j, or SQL when Neo4j is off), runs it,
      fixes its own query if the database rejects it, and answers only from the returned rows.`)}
    <div class="card"><div class="chips" style="margin-bottom:10px">${ex.map((q) => `<button class="chip" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>
      <form class="composer" id="ask-form" style="border:0;padding:0"><input class="in" id="ask-in" placeholder="Ask anything about this plan…" maxlength="500" ${S.model ? "" : "disabled"}>
      <button class="btn btn-primary" id="ask-btn" ${S.model ? "" : "disabled"}>${S.qaBusy ? '<span class="spin"></span>' : "Ask"}</button></form>
      ${S.model ? "" : `<div class="warnbox">Needs an LLM; this server runs in rule-only mode.</div>`}</div>
    <div class="grid" id="answers" style="margin-top:14px"></div>`;
  renderAnswers();
  $("#ask-form").onsubmit = (e) => { e.preventDefault(); ask($("#ask-in").value); };
  $$("[data-q]").forEach((b) => (b.onclick = () => ask(b.dataset.q)));
}

function renderAnswers() {
  const box = $("#answers");
  if (!box) return;
  box.innerHTML = (S.qaBusy ? `<div class="answer"><span class="typing"><i></i><i></i><i></i></span> querying the plan…</div>` : "")
    + S.qa.slice().reverse().map((r) => {
      const cols = r.rows && r.rows.length ? Object.keys(r.rows[0]) : [];
      return `<div class="answer"><div class="q">Q: ${esc(r.question)}</div><div>${md(r.answer || "(no answer) " + (r.error || ""))}</div>
      <div class="row small muted" style="margin-top:6px"><span class="pill ${r.engine === "neo4j" ? "blue" : "violet"}">${esc(r.engine)}</span>
        <span>${r.attempts} quer${r.attempts === 1 ? "y" : "ies"} · ${r.query_errors} self-corrected · ${fmtN(r.latency_ms / 1000, 1)} s</span></div>
      <details><summary class="small" style="cursor:pointer;margin-top:6px">Show query and rows</summary>
        <pre>${esc(r.cypher || "")}</pre>
        ${cols.length ? `<div class="table-wrap" style="max-height:260px"><table class="t"><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
        <tbody>${r.rows.slice(0, 50).map((row) => `<tr>${cols.map((c) => `<td>${esc(typeof row[c] === "object" ? JSON.stringify(row[c]) : row[c])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : `<div class="small muted">No rows.</div>`}
      </details></div>`;
    }).join("");
}

async function ask(q) {
  q = (q || "").trim();
  if (!q || S.qaBusy) return;
  S.qaBusy = true; renderAnswers();
  const inp = $("#ask-in"); if (inp) inp.value = "";
  try { S.qa.push(await api(`runs/${S.runId}/ask`, { method: "POST", body: { question: q, model: S.model } })); }
  catch (e) { S.qa.push({ question: q, answer: "", error: e.message, attempts: 0, query_errors: 0, latency_ms: 0, engine: "error", rows: [] }); }
  S.qaBusy = false;
  if (S.view === "ask") renderAnswers();
}

// ============================================================================ 7. audit
async function viewAudit() {
  if (S.runId) { try { S.trace = await api(`runs/${S.runId}/trace`); } catch (e) { toast(e.message, true); } }
  const T = S.trace;
  if (!T) { $("#view").innerHTML = `<div class="empty"><h2>No run yet</h2></div>`; return; }
  const s = T.summary;
  const ver = T.events.filter((e) => e.kind === "verification").length;
  const kinds = [...new Set(T.events.map((e) => e.kind))];
  S.auditKinds = S.auditKinds || new Set(kinds.filter((k) => ["llm", "tool", "verification", "fallback"].includes(k)));
  const maxMs = Math.max(1, ...T.timings.map((t) => t.ms));
  $("#view").innerHTML = `
    ${head(7, "Audit trail", `Every node, LLM call, tool call, verification and fallback is recorded (<code>trace.jsonl</code>), so any
      decision in the plan can be traced back.`, `<a class="btn btn-sm" href="${fileUrl("trace.jsonl")}">Download trace.jsonl</a>`)}
    <div class="kpis">${kpi(fmtN(s.llm_calls), "LLM calls", C.blue)}${kpi(fmtN((s.tokens_in || 0) + (s.tokens_out || 0)), "tokens", C.violet)}
      ${kpi(fmtN(s.tool_calls), "tool calls", C.aqua, `${s.tool_errors} rejected/errors`)}${kpi(fmtN(ver), "verifier rejections", C.orange)}
      ${kpi(fmtN(s.fallbacks), "fallbacks", C.critical)}${kpi(fmtN((s.llm_latency_ms || 0) / 1000, 1) + " s", "time waiting on LLM", C.ink3)}</div>
    <div class="grid g2">
      <div class="card"><h2>Time per step</h2><p class="sub">All rounds included</p>
        ${T.timings.sort((a, b) => b.ms - a.ms).map((t) => `<div class="row" style="gap:8px;margin:5px 0"><span class="small" style="width:170px">${esc(t.node)}</span>
          <span style="flex:1"><i style="display:block;height:11px;width:${(t.ms / maxMs) * 100}%;background:${C.blue};border-radius:0 4px 4px 0;min-width:2px"></i></span>
          <b class="small" style="width:56px;text-align:right">${fmtN(t.ms / 1000, 1)} s</b></div>`).join("")}</div>
      <div class="card"><h2>Agents</h2><p class="sub">Calls per agent</p>
        <table class="t"><thead><tr><th>Agent</th><th>LLM calls</th><th>Tool calls</th><th>Errors</th></tr></thead><tbody>
        ${Object.entries(s.by_agent || {}).map(([a, v]) => `<tr><td>${esc(a)}</td><td class="num">${v.llm_calls ?? 0}</td><td class="num">${v.tool_calls ?? 0}</td><td class="num">${(v.llm_errors ?? 0) + (v.tool_errors ?? 0)}</td></tr>`).join("")}
        </tbody></table></div></div>
    <div class="card" style="margin-top:16px"><div class="row"><h2>Event log</h2><span class="spacer"></span>
      <div class="chips">${kinds.map((k) => `<button class="chip" data-kind="${esc(k)}" style="${S.auditKinds.has(k) ? `border-color:${C.blue};color:${C.blue};background:${C.soft}` : ""}">${esc(k)}</button>`).join("")}</div></div>
      <div class="table-wrap" style="margin-top:10px"><table class="t"><thead><tr><th>Kind</th><th>Name</th><th>Agent</th><th>Status</th><th>Model</th><th>ms</th><th>Detail</th></tr></thead><tbody>
      ${T.events.filter((e) => S.auditKinds.has(e.kind)).map((e) => `<tr><td>${esc(e.kind)}</td><td>${esc(e.name)}</td><td>${esc(e.agent || "")}</td>
        <td>${e.status && e.status !== "ok" ? `<span class="pill bad">${esc(e.status)}</span>` : esc(e.status || "")}</td><td class="small">${esc(e.model ? modelName("x:" + e.model).replace(/^x · /, "") : "")}</td>
        <td class="num">${fmtN(e.latency_ms)}</td><td class="small wrap">${esc(String(e.error || e.reason || e.output || e.input || e.progress || "").slice(0, 220))}</td></tr>`).join("")}
      </tbody></table></div></div>`;
  $$("[data-kind]").forEach((b) => (b.onclick = () => { const k = b.dataset.kind; S.auditKinds.has(k) ? S.auditKinds.delete(k) : S.auditKinds.add(k); viewAudit(); }));
}

let resizeT;
window.addEventListener("resize", () => { clearTimeout(resizeT); resizeT = setTimeout(() => { if (S.view === "plan" && S.plan) drawWaveChart(); }, 200); });

boot();
