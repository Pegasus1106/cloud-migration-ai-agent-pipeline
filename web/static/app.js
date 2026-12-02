/* CloMap web app: a dependency-free single-page client for the FastAPI backend in web/server.py.
   The API, payload keys and state machine are unchanged; this file only renders them.
   Everything that comes from the API, the model or an uploaded CSV passes through esc() before it reaches innerHTML. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const md = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
const fmtN = (v, d = 0) => (v == null || isNaN(v) ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }));
const fmtUSD = (v) => (v == null ? "—" : "$" + fmtN(v));
const fmtGB = (v) => (v == null ? "—" : v >= 1000 ? fmtN(v / 1000, 1) + " TB" : fmtN(v) + " GB");
const pct = (v) => (v == null ? "—" : fmtN(v, v % 1 ? 1 : 0) + "%");
const pad2 = (i) => String(i).padStart(2, "0");
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const session = {   // the access code lives for the browser session only
  get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { sessionStorage.setItem(k, v); } catch { /* private mode */ } },
};
const prefs = {     // per-viewer conveniences (theme, mascot)
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* storage blocked */ } },
};

const STEPS = [
  { id: "data", t: "Inventory" },
  { id: "constraints", t: "Constraints" },
  { id: "run", t: "Run & review" },
  { id: "plan", t: "Plan" },
  { id: "graph", t: "Dependency map" },
  { id: "ask", t: "Ask the plan" },
  { id: "audit", t: "Audit trail" },
];
const REQUIRED_COLS = ["Server_ID", "Hostname", "OS_Version", "Allocated_vCPU", "Allocated_RAM_GB", "Peak_CPU_Pct",
  "Avg_CPU_Pct", "Storage_GB", "App_Name", "Business_Tags", "Outbound_Connections"];

const S = {
  code: session.get("p1code") || "", meta: null, health: null, offline: false, datasets: [], dsId: null, ds: null,
  model: null, chat: { sid: null, msgs: [], busy: false }, form: null, warnings: [], confirmed: null,
  opts: { use_llm: true, repair: true, explain: true, same_wave: true },
  runId: null, run: null, events: [], plan: null, trace: null, qa: [], qaBusy: false, view: "data", poll: null,
  table: { q: "", wave: "", risk: "", sort: "Wave_ID", dir: 1 }, graphApps: null, auditKinds: null,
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
  try { data = await r.json(); } catch { /* empty body */ }
  if (!r.ok) throw new Error((data && data.detail) || `${r.status} ${r.statusText}`);
  return data;
}

// Resolves true once a valid code is stored, false if the visitor cancels. Concurrent 401s share one prompt.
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
        S.code = code; session.set("p1code", code); ok = true; dlg.close();
      } catch (err) { $("#auth-error").textContent = err.message; }
    };
    $("#auth-cancel").onclick = () => dlg.close();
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

// mascot + status hooks (dodo.js listens; it never calls the backend)
const activity = (state, extra = {}) => document.dispatchEvent(new CustomEvent("clomap:activity", { detail: { state, ...extra } }));

// tooltip on any [data-tip] (content is built from esc()'d strings)
document.addEventListener("mousemove", (e) => {
  const el = e.target.closest?.("[data-tip]");
  const tip = $("#tooltip");
  if (!el) { tip.classList.remove("show"); return; }
  tip.innerHTML = el.getAttribute("data-tip");
  const x = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 10);
  const y = Math.min(e.clientY + 14, window.innerHeight - tip.offsetHeight - 10);
  tip.style.left = x + "px"; tip.style.top = y + "px"; tip.classList.add("show");
});

// ------------------------------------------------------------------------------------------- tabs
function stepState(id) {
  const planReady = !!S.plan;
  switch (id) {
    case "data": return { on: true, done: !!S.dsId };
    case "constraints": return { on: !!S.ds, done: !!S.confirmed };
    case "run": return { on: !!S.confirmed || !!S.runId, done: planReady };
    case "plan": case "graph": case "ask": return { on: planReady, done: false };
    case "audit": return { on: !!S.runId, done: false };
  }
  return { on: false, done: false };
}

function renderTabs() {
  $("#steps").innerHTML = STEPS.map((st, i) => {
    const s = stepState(st.id), sel = S.view === st.id;
    return `<button class="tab${s.done ? " done" : ""}" type="button" role="tab" id="tab-${st.id}" data-go="${st.id}"
      aria-selected="${sel}" aria-controls="view" tabindex="${sel ? 0 : -1}" ${s.on ? "" : "disabled"}>
      <span class="idx">${pad2(i + 1)}</span>${st.t}</button>`;
  }).join("");
  const meta = [];
  if (S.ds) meta.push(S.ds.id.startsWith("upload-") ? "uploaded inventory" : S.ds.id);
  if (S.runId) meta.push("run " + S.runId);
  $("#console-meta").textContent = meta.join(" · ");
}

const VIEWS = {};
function go(view, { scroll = false, focus = false } = {}) {
  if (!stepState(view).on) return;
  S.view = view;
  renderTabs();
  $("#view").setAttribute("aria-labelledby", "tab-" + view);
  VIEWS[view]();
  if (scroll) scrollToConsole();
  if (focus) $("#tab-" + view)?.focus({ preventScroll: true });
}

function scrollToConsole() {
  const c = $("#console");
  const top = c.getBoundingClientRect().top;
  if (top < 0 || top > window.innerHeight * 0.5) c.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "start" });
}

$("#steps").addEventListener("keydown", (e) => {
  if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(e.key)) return;
  const tabs = $$(".tab:not(:disabled)", $("#steps"));
  const i = tabs.indexOf(document.activeElement);
  let n = i;
  if (e.key === "ArrowRight") n = (i + 1) % tabs.length;
  if (e.key === "ArrowLeft") n = (i - 1 + tabs.length) % tabs.length;
  if (e.key === "Home") n = 0;
  if (e.key === "End") n = tabs.length - 1;
  e.preventDefault();
  go(tabs[n].dataset.go, { focus: true });
});

document.addEventListener("click", (e) => {
  const t = e.target.closest?.("[data-start],[data-unlock],[data-retry],[data-go]");
  if (!t || t.disabled) return;
  if (t.hasAttribute("data-start")) { e.preventDefault(); startPlanning(); return; }
  if (t.hasAttribute("data-unlock")) { e.preventDefault(); unlock(); return; }
  if (t.hasAttribute("data-retry")) { e.preventDefault(); location.reload(); return; }
  if (t.hasAttribute("data-go")) { e.preventDefault(); go(t.dataset.go, { scroll: t.getAttribute("role") !== "tab" }); }
});

// ------------------------------------------------------------------------------------------- boot
const locked = () => !!S.meta?.auth_required && !S.code;

async function loadDatasets(prompt) {
  if (S.datasets.length) return true;
  if (locked() && !prompt) return false;
  try { S.datasets = await api("datasets"); return true; }
  catch (e) { if (prompt && !(e instanceof AuthCancelled)) toast(e.message, true); return false; }
}

async function unlock() {
  if (await loadDatasets(true) && S.view === "data") viewData();
}

async function startPlanning() {
  $("#planner").scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "start" });
  if (!S.offline && !S.datasets.length) await unlock();
  setTimeout(() => $("#tab-" + S.view)?.focus({ preventScroll: true }), reducedMotion() ? 0 : 500);
}

function renderStatus() {
  const mb = $("#model-badge"), gb = $("#graph-badge");
  if (S.offline) { mb.className = "chip-status warn"; mb.innerHTML = `<span class="dot"></span>server unreachable`; }
  else if (S.model) { mb.className = "chip-status ok"; mb.innerHTML = `<span class="dot"></span>${esc(modelName(S.model))}`; mb.title = S.model; }
  else { mb.className = "chip-status warn"; mb.innerHTML = `<span class="dot"></span>rule-only mode`; }
  gb.className = "chip-status hide-sm" + (S.health?.neo4j ? " ok" : "");
  gb.innerHTML = `<span class="dot"></span>${S.health?.neo4j ? "neo4j graph" : "networkx + sqlite"}`;
}

function modelName(spec) {
  if (!spec) return "rules";
  const [p, m] = [spec.split(":")[0], spec.split(":").slice(1).join(":")];
  const nice = m.replace(/^us\./, "").replace(/-v\d+:\d+$/, "").replace(/-\d{8}$/, "").replace(/^(amazon|anthropic)\./, "");
  return `${{ bedrock: "bedrock", openai: "openai", gemini: "gemini", asu: "asu voyager" }[p] || p} · ${nice}`;
}

async function boot() {
  const qs = new URLSearchParams(location.search);
  if (qs.get("code")) {  // shared links carry the access code; keep it out of the address bar afterwards
    S.code = qs.get("code"); session.set("p1code", S.code);
    qs.delete("code"); history.replaceState(null, "", location.pathname + (qs.toString() ? "?" + qs : "") + location.hash);
  }
  initTheme(); initParallax(); initReveal(); initPhotos(); initDodo(); initDetails(); initRail();
  renderTabs(); viewData();
  try {
    [S.meta, S.health] = await Promise.all([api("meta"), api("health")]);
  } catch (e) { S.offline = true; }
  S.model = S.meta?.default_model || null;
  if (!S.model) S.opts.use_llm = false;
  renderStatus();
  if (!S.offline) await loadDatasets(false);
  if (S.view === "data") viewData();
}

// ============================================================================ 01 inventory
const stepHead = (title, desc, right = "") => `<div class="step-head"><div><h3>${title}</h3>${desc ? `<p>${desc}</p>` : ""}</div>${right}</div>`;

function viewData() {
  const head = stepHead("Choose an inventory", `Start with a sample portfolio or upload a discovery CSV.
    Each run plans one inventory.`);
  const v = $("#view");
  if (S.offline) {
    v.innerHTML = head + `<div class="lock"><h4>The planner can't be reached right now.</h4><p>The page loaded, but the API did
      not answer. Please try again in a minute.</p><button class="btn" type="button" data-retry>Try again</button></div>`;
    return;
  }
  if (locked() && !S.datasets.length) {
    v.innerHTML = head + `<div class="lock"><h4>Access code required</h4><p>Every run spends AI credits, so the planner
      asks for an access code. If you followed a shared link, it is filled in for you.</p>
      <button class="btn btn-primary" type="button" data-unlock>Enter access code</button></div>`;
    return;
  }
  if (!S.datasets.length) {
    v.innerHTML = head + `<div class="card stack" aria-busy="true">${"<div class=\"skeleton\"></div>".repeat(5)}</div>`;
    return;
  }
  const lim = S.meta?.limits || {};
  v.innerHTML = head + `
    <div class="grid-inv">
      <div class="card flush">
        <table class="tbl pick">
          <caption class="vh">Inventories you can plan</caption>
          <thead><tr><th><span class="vh">Select</span></th><th>ID</th><th>Inventory</th><th class="num">Servers</th>
            <th class="num hide-sm">Dependencies</th><th class="num hide-sm">Data</th></tr></thead>
          <tbody>${S.datasets.map((d) => `<tr class="${S.dsId === d.id ? "on" : ""}" data-ds="${esc(d.id)}">
            <td><input type="radio" name="ds" id="ds-${esc(d.id)}" value="${esc(d.id)}" ${S.dsId === d.id ? "checked" : ""}></td>
            <td class="mono">${esc(d.id.startsWith("upload-") ? "CSV" : d.id)}</td>
            <td><label for="ds-${esc(d.id)}"><b>${esc(d.label)}</b></label><span class="blurb">${esc(d.blurb)}</span></td>
            <td class="num mono">${fmtN(d.servers)}</td><td class="num mono hide-sm">${fmtN(d.dependencies)}</td>
            <td class="num mono hide-sm">${esc(d.transfer_tb)} TB</td></tr>`).join("")}</tbody>
        </table>
      </div>
      <div class="stack">
        <label class="drop" id="drop">
          <input class="vh" type="file" id="file" accept=".csv,text/csv">
          <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M12 15V4m0 0L7.5 8.5M12 4l4.5 4.5M5 15v3.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V15" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
          <b>Upload a discovery CSV</b>
          <span class="small muted">Drop a file here or click to browse. Up to ${esc(lim.max_upload_mb ?? 2)} MB and
            ${fmtN(lim.max_servers ?? 1000)} servers.</span>
        </label>
        <div class="card">
          <h4>CSV columns</h4>
          <p class="small muted" style="margin-top:6px">Required:</p>
          <p class="mono small" style="color:var(--text-2);margin-top:4px;line-height:1.7">${REQUIRED_COLS.join(", ")}</p>
          <p class="small muted" style="margin-top:8px">Optional: <span class="mono">Transfer_GB, Current_Monthly_Cost,
            Early_Migration_Requested</span>. Transfer volume defaults to storage.</p>
        </div>
      </div>
    </div>
    <div id="ds-detail" class="mt"></div>`;
  $$("tr[data-ds]", v).forEach((tr) => tr.addEventListener("click", (e) => {
    if (e.target.closest("input, label")) return;   // the radio's own change event handles these
    const r = $("input", tr); r.checked = true; selectDataset(tr.dataset.ds);
  }));
  $$("input[name=ds]", v).forEach((r) => r.addEventListener("change", () => selectDataset(r.value)));
  const drop = $("#drop"), file = $("#file");
  file.onchange = () => file.files[0] && upload(file.files[0]);
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); e.dataTransfer.files[0] && upload(e.dataTransfer.files[0]); };
  if (S.ds) renderDsDetail();
}
VIEWS.data = viewData;

async function selectDataset(id) {
  if (S.dsId === id && S.ds) return;
  resetAfterData();
  S.dsId = id;
  $$("tr[data-ds]").forEach((tr) => tr.classList.toggle("on", tr.dataset.ds === id));
  $("#ds-detail").innerHTML = `<div class="card row"><span class="spin"></span><span class="small">Loading the inventory…</span></div>`;
  try { S.ds = await api("datasets/" + encodeURIComponent(id)); }
  catch (e) { if (!(e instanceof AuthCancelled)) toast(e.message, true); $("#ds-detail").innerHTML = ""; return; }
  renderDsDetail(); renderTabs();
}

async function upload(f) {
  const fd = new FormData(); fd.append("file", f);
  $("#ds-detail").innerHTML = `<div class="card row"><span class="spin"></span><span class="small">Validating ${esc(f.name)}…</span></div>`;
  activity("busy", { text: "Validating your CSV against the data contract…" });
  try {
    const d = await api("datasets", { method: "POST", form: fd });
    resetAfterData(); S.dsId = d.id; S.ds = d;
    S.datasets = S.datasets.filter((x) => !x.id.startsWith("upload-"));
    S.datasets.push({ id: d.id, label: f.name, blurb: "Uploaded inventory", servers: d.servers, dependencies: d.dependencies,
      transfer_tb: d.transfer_tb });
    viewData(); renderTabs(); toast("Inventory uploaded and validated");
  } catch (e) { $("#ds-detail").innerHTML = ""; if (!(e instanceof AuthCancelled)) toast(e.message, true); }
  activity("idle");
}

function resetAfterData() {
  stopPoll();
  Object.assign(S, { ds: null, chat: { sid: null, msgs: [], busy: false }, form: null, warnings: [], confirmed: null,
    runId: null, run: null, events: [], plan: null, trace: null, qa: [], graphApps: null, auditKinds: null });
}

const spec = (v, l, d = "") => `<div><div class="v">${v}</div><div class="l">${l}</div>${d ? `<div class="d">${d}</div>` : ""}</div>`;

function renderDsDetail() {
  const d = S.ds;
  const apps = [...d.applications].sort((a, b) => b.gb - a.gb);
  $("#ds-detail").innerHTML = `
    <div class="specs">${spec(fmtN(d.servers), "servers")}${spec(fmtN(d.dependencies), "dependencies")}
      ${spec(fmtN(d.apps), "applications")}${spec(esc(d.transfer_tb) + " TB", "to transfer")}
      ${spec(fmtN(d.incomplete), "incomplete records", d.incomplete ? "flagged for review" : "")}</div>
    <div class="grid2">
      <div class="card flush"><div class="card-head"><div><h4>Applications</h4><span class="small muted">Largest first</span></div></div>
        <div class="table-wrap" style="max-height:300px;border:0;border-radius:0"><table class="tbl">
          <thead><tr><th>Application</th><th class="num">Servers</th><th class="num">Volume</th></tr></thead>
          <tbody>${apps.map((a) => `<tr><td><b>${esc(a.name)}</b>${a.early_flag ? ` <span class="flag" data-tip="Flagged Early_Migration_Requested in the CSV">csv early</span>` : ""}</td>
            <td class="num mono">${a.servers}</td><td class="num mono">${fmtGB(a.gb)}</td></tr>`).join("")}</tbody></table></div></div>
      <div class="card flush"><div class="card-head"><div><h4>Preview</h4><span class="small muted">First rows after cleaning and normalization</span></div></div>
        <div class="table-wrap" style="max-height:300px;border:0;border-radius:0"><table class="tbl">
          <thead><tr><th>Server</th><th>Host</th><th>App</th><th>OS</th><th class="num">vCPU</th><th class="num">GB</th></tr></thead>
          <tbody>${d.preview.map((r) => `<tr><td class="mono">${esc(r.Server_ID)}</td><td>${esc(r.Hostname)}</td><td>${esc(r.App_Name)}</td>
            <td>${esc(r.OS_Version)}</td><td class="num mono">${fmtN(r.Allocated_vCPU)}</td><td class="num mono">${fmtN(r.Transfer_GB)}</td></tr>`).join("")}</tbody></table></div></div>
    </div>
    <div class="actions-end"><button class="btn btn-primary" type="button" id="to-constraints" data-go="constraints">Continue to constraints</button></div>`;
}

// ============================================================================ 02 constraints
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
  ex.push(a3 ? "Move ERP early." : "Ignore the CSV early flags and keep waves under 4 TB.");
  return ex;
}

function modelSelect(id = "model-sel") {
  const models = S.meta?.models || [];
  if (!models.length) return `<span class="status-pill warn">rule-only mode</span>`;
  return `<div><label class="field-label" for="${id}" style="margin-bottom:5px">Agent model</label>
    <select class="input mono" id="${id}" style="width:auto;min-width:min(260px,100%);max-width:100%;height:36px">
    ${models.map((m) => `<option value="${esc(m.spec)}" ${m.spec === S.model ? "selected" : ""}>${esc(m.provider)} · ${esc(m.model)}</option>`).join("")}
    </select></div>`;
}
function bindModelSelect(id = "model-sel") {
  const sel = $("#" + id);
  if (sel) sel.onchange = () => { S.model = sel.value; S.chat.sid = null; renderStatus(); toast("Agent model: " + modelName(S.model)); };
}

function viewConstraints() {
  if (!S.form) S.form = defaultForm();
  const llm = !!S.model;
  $("#view").innerHTML = stepHead("Describe your constraints", `Write them the way you would to a colleague. The Constraint
      Agent looks names up in the inventory, asks when something is ambiguous, and fills in the configuration form.
      Nothing runs until you confirm it.`, modelSelect()) + `
    <div class="grid-chat">
      <section class="card flush chat" aria-label="Chat with the Constraint Agent">
        <div class="card-head"><div><h4>Constraint Agent</h4><span class="small muted">${llm ? "Turns your request into settings" : "No LLM is configured on this server"}</span></div>
          <span class="status-pill ${llm ? "ok" : "warn"}" id="chat-state">${llm ? "ready" : "offline"}</span></div>
        <div class="msgs" id="msgs" aria-live="polite"></div>
        <div class="examples">${llm ? examplePrompts().map((p) => `<button class="example" type="button" data-ex="${esc(p)}">${esc(p)}</button>`).join("") : ""}</div>
        <form class="composer" id="composer">
          <label class="vh" for="prompt">Message to the Constraint Agent</label>
          <textarea class="input" id="prompt" rows="2" placeholder="${llm ? "Keep waves under 3 TB and move CRM early…" : "Use the configuration form instead"}" ${llm ? "" : "disabled"}></textarea>
          <button class="btn btn-primary" id="send" ${llm ? "" : "disabled"}>Send</button>
        </form>
      </section>
      <section class="card" id="cfg-card" aria-label="Configuration"></section>
    </div>`;
  renderMsgs(); renderCfg();
  $("#composer").onsubmit = (e) => { e.preventDefault(); sendChat($("#prompt").value); };
  $("#prompt").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat($("#prompt").value); } };
  $$("[data-ex]").forEach((b) => (b.onclick = () => sendChat(b.dataset.ex)));
  bindModelSelect();
}
VIEWS.constraints = viewConstraints;

function renderMsgs() {
  const box = $("#msgs");
  if (!box) return;
  const intro = `<div class="msg bot"><span class="who">constraint_agent</span>Tell me your migration constraints: a per-wave
transfer limit, applications or servers that must move early, whether to start with a pilot wave, or the target cloud.</div>`;
  box.innerHTML = intro + S.chat.msgs.map((m) => m.role === "sys" ? `<div class="msg sys">${esc(m.content)}</div>`
    : `<div class="msg ${m.role === "user" ? "user" : "bot"}"><span class="who">${m.role === "user" ? "you" : "constraint_agent"}</span>${md(m.content)}</div>`).join("")
    + (S.chat.busy ? `<div class="msg bot"><span class="who">constraint_agent</span><span class="typing"><i></i><i></i><i></i></span>grounding your request in the inventory…</div>` : "");
  box.scrollTop = box.scrollHeight;
  const st = $("#chat-state");
  if (st && S.model) { st.className = "status-pill " + (S.chat.busy ? "run" : "ok"); st.textContent = S.chat.busy ? "thinking" : "ready"; }
}

async function sendChat(text) {
  text = (text || "").trim();
  if (!text || S.chat.busy) return;
  S.chat.msgs.push({ role: "user", content: text });
  S.chat.busy = true; renderMsgs();
  const p = $("#prompt"); if (p) p.value = "";
  if ($("#send")) $("#send").disabled = true;
  activity("busy", { text: "Grounding your request in the inventory…" });
  try {
    const r = await api("chat", { method: "POST", body: { message: text, session_id: S.chat.sid, dataset_id: S.dsId, model: S.model } });
    S.chat.sid = r.session_id;
    S.chat.msgs.push({ role: "bot", content: r.reply });
    if (r.proposed) {
      S.form = { ...defaultForm(), ...r.proposed }; S.warnings = r.warnings || []; S.confirmed = null;
      S.chat.msgs.push({ role: "sys", content: "Proposal loaded into the configuration. Review it and confirm." });
    }
  } catch (e) {
    S.chat.msgs.push({ role: "sys", content: "Error: " + e.message });
  }
  S.chat.busy = false;
  activity("idle");
  if (S.view === "constraints") { renderMsgs(); renderCfg(); if ($("#send")) $("#send").disabled = false; }
  renderTabs();
}

function validateForm(f) {
  const e = {};
  const gb = Number(f.max_transfer_gb);
  if (f.max_transfer_gb === "" || f.max_transfer_gb == null || !Number.isFinite(gb)) e.gb = "Enter the wave limit in GB.";
  else if (gb <= 0) e.gb = "The wave limit must be above 0 GB.";
  else if (gb > 1000000) e.gb = "The wave limit can be at most 1,000,000 GB.";
  if (f.pilot_wave) {
    const n = Number(f.pilot_max_servers);
    if (!Number.isInteger(n) || n < 1 || n > 50) e.ps = "Use a whole number from 1 to 50.";
    const pg = Number(f.pilot_max_gb);
    if (f.pilot_max_gb === "" || !Number.isFinite(pg) || pg <= 0) e.pg = "The pilot limit must be above 0 GB.";
  }
  return e;
}

function renderCfg() {
  const f = S.form, d = S.ds;
  const apps = [...d.applications].sort((a, b) => a.name.localeCompare(b.name));
  const fromAgent = S.chat.sid && f.source_request;
  const box = $("#cfg-card");
  box.innerHTML = `<form id="cfg-form" novalidate>
    <div class="row" style="justify-content:space-between;margin-bottom:16px"><h4>Configuration</h4>
      <span class="small muted">${fromAgent ? "Proposed by the agent; edit anything" : "Fill in, or let the agent propose"}</span></div>
    <div class="field">
      <label class="field-label" for="f-gb">Wave limit <span class="hint">data transferred per wave</span></label>
      <div class="input-unit"><input class="input mono" id="f-gb" type="number" inputmode="decimal" min="1" max="1000000" step="100"
        value="${esc(f.max_transfer_gb)}" aria-describedby="e-gb"><span class="unit">GB</span></div>
      <div class="presets" role="group" aria-label="Common wave limits">${[2000, 2500, 3000, 4000].map((v) =>
        `<button type="button" class="preset" data-preset="${v}" aria-pressed="${Number(f.max_transfer_gb) === v}">${fmtN(v)}</button>`).join("")}</div>
      <div class="field-error" id="e-gb" aria-live="polite"></div>
    </div>
    <div class="field">
      <span class="field-label" id="l-cloud">Target cloud</span>
      <div class="seg" role="group" aria-labelledby="l-cloud">${[["AWS", "AWS"], ["AZURE", "Azure"]].map(([v, l]) =>
        `<button type="button" data-cloud="${v}" aria-pressed="${f.target_cloud === v}">${l}</button>`).join("")}</div>
      <div class="field-help" id="cloud-help"></div>
    </div>
    <div class="field">
      <span class="field-label">Region <span class="hint">price catalog</span></span>
      <div class="readonly"><span>us-east-1</span><span class="small muted">fixed</span></div>
    </div>
    <div class="field">
      <label class="field-label" for="f-appq">Move these applications early <span class="hint" id="c-apps"></span></label>
      <input class="input" id="f-appq" type="search" placeholder="Filter ${apps.length} applications" autocomplete="off">
      <div class="checklist" id="f-apps" role="group" aria-label="Applications to move early" style="margin-top:6px">${apps.map((a) =>
        `<label data-name="${esc(a.name.toLowerCase())}"><input type="checkbox" value="${esc(a.name)}" ${f.early_app_names.includes(a.name) ? "checked" : ""}>${esc(a.name)}
          <span class="n">${a.servers} srv${a.early_flag ? " · csv flag" : ""}</span></label>`).join("")}</div>
    </div>
    <div class="field">
      <label class="field-label" for="f-srvq">…and these servers <span class="hint" id="c-srv"></span></label>
      <input class="input mono" id="f-srvq" type="search" placeholder="Filter ${d.server_ids.length} server IDs" autocomplete="off">
      <div class="checklist" id="f-srv" role="group" aria-label="Servers to move early" style="margin-top:6px;max-height:150px">${d.server_ids.map((s) =>
        `<label data-name="${esc(s.toLowerCase())}"><input type="checkbox" value="${esc(s)}" ${f.early_server_ids.includes(s) ? "checked" : ""}><span class="mono">${esc(s)}</span></label>`).join("")}</div>
    </div>
    <label class="switch"><input type="checkbox" id="f-honor" ${f.honor_early_migration_flags ? "checked" : ""}>
      <span class="s-text"><b>Honor the CSV's early-migration flags</b><span>Servers marked Early_Migration_Requested count as early requests.</span></span></label>
    <label class="switch"><input type="checkbox" id="f-pilot" ${f.pilot_wave ? "checked" : ""}>
      <span class="s-text"><b>Start with a pilot wave</b><span>Wave 0 holds a few small, low-risk, isolated servers to prove the process.</span></span></label>
    <div class="grid2" id="pilot-fields" ${f.pilot_wave ? "" : "hidden"} style="margin-top:6px">
      <div class="field"><label class="field-label" for="f-ps">Pilot servers <span class="hint">1–50</span></label>
        <input class="input mono" id="f-ps" type="number" min="1" max="50" step="1" value="${esc(f.pilot_max_servers)}" aria-describedby="e-ps">
        <div class="field-error" id="e-ps" aria-live="polite"></div></div>
      <div class="field"><label class="field-label" for="f-pg">Pilot data</label>
        <div class="input-unit"><input class="input mono" id="f-pg" type="number" min="1" step="100" value="${esc(f.pilot_max_gb)}" aria-describedby="e-pg"><span class="unit">GB</span></div>
        <div class="field-error" id="e-pg" aria-live="polite"></div></div>
    </div>
    ${(S.warnings || []).map((w) => `<div class="notice">${esc(w)}</div>`).join("")}
    ${f.notes ? `<div class="notice info">Agent notes: ${esc(f.notes)}</div>` : ""}
    <div class="actions-end" style="align-items:center"><span class="small muted" id="cfg-status" aria-live="polite"></span>
      <button class="btn btn-primary" id="f-confirm" type="submit">Confirm configuration</button></div>
  </form>`;
  bindCfg(); updateCfg();
}

function bindCfg() {
  const f = S.form;
  const dirty = () => { if (S.confirmed) { S.confirmed = null; renderTabs(); } updateCfg(); };
  const num = (el, key) => el.addEventListener("input", () => { f[key] = el.value === "" ? "" : Number(el.value); dirty(); });
  num($("#f-gb"), "max_transfer_gb"); num($("#f-ps"), "pilot_max_servers"); num($("#f-pg"), "pilot_max_gb");
  $$("[data-preset]").forEach((b) => (b.onclick = () => { $("#f-gb").value = b.dataset.preset; f.max_transfer_gb = Number(b.dataset.preset); dirty(); }));
  $$("[data-cloud]").forEach((b) => (b.onclick = () => { f.target_cloud = b.dataset.cloud; dirty(); }));
  const filter = (input, box) => input.addEventListener("input", () => {
    const q = input.value.trim().toLowerCase();
    $$("label", box).forEach((l) => (l.style.display = l.dataset.name.includes(q) ? "" : "none"));
  });
  filter($("#f-appq"), $("#f-apps")); filter($("#f-srvq"), $("#f-srv"));
  $("#f-apps").addEventListener("change", () => { f.early_app_names = $$("#f-apps input:checked").map((i) => i.value); dirty(); });
  $("#f-srv").addEventListener("change", () => { f.early_server_ids = $$("#f-srv input:checked").map((i) => i.value); dirty(); });
  $("#f-honor").onchange = (e) => { f.honor_early_migration_flags = e.target.checked; dirty(); };
  $("#f-pilot").onchange = (e) => { f.pilot_wave = e.target.checked; $("#pilot-fields").hidden = !f.pilot_wave; dirty(); };
  $("#cfg-form").onsubmit = (e) => {
    e.preventDefault();
    const errs = validateForm(f);
    if (Object.keys(errs).length) { updateCfg(true); return; }
    const def = defaultForm();
    const ps = Number(f.pilot_max_servers), pg = Number(f.pilot_max_gb);
    S.confirmed = { ...f, max_transfer_gb: Number(f.max_transfer_gb),
      pilot_max_servers: Number.isInteger(ps) && ps >= 1 && ps <= 50 ? ps : def.pilot_max_servers,
      pilot_max_gb: Number.isFinite(pg) && pg > 0 ? pg : def.pilot_max_gb,
      source_request: f.source_request || "web form" };
    toast("Configuration confirmed");
    go("run", { scroll: true });
  };
}

function updateCfg(focusFirst = false) {
  const f = S.form, errs = validateForm(f);
  [["gb", "f-gb"], ["ps", "f-ps"], ["pg", "f-pg"]].forEach(([k, id]) => {
    const el = $("#" + id), msg = $("#e-" + k);
    if (!el) return;
    el.setAttribute("aria-invalid", errs[k] ? "true" : "false");
    msg.textContent = errs[k] || "";
  });
  $$("[data-preset]").forEach((b) => b.setAttribute("aria-pressed", String(Number(f.max_transfer_gb) === Number(b.dataset.preset))));
  $$("[data-cloud]").forEach((b) => b.setAttribute("aria-pressed", String(f.target_cloud === b.dataset.cloud)));
  $("#cloud-help").textContent = f.target_cloud === "AZURE"
    ? "Azure plans are sized but not priced: the price catalog covers AWS only."
    : "Instances are priced from a static us-east-1 On-Demand catalog (compute only).";
  $("#c-apps").textContent = `${f.early_app_names.length} selected`;
  $("#c-srv").textContent = `${f.early_server_ids.length} selected`;
  const n = Object.keys(errs).length;
  $("#f-confirm").disabled = n > 0;
  $("#cfg-status").textContent = n ? `${n} field${n > 1 ? "s" : ""} to fix` : S.confirmed ? "Confirmed" : "Ready to confirm";
  if (focusFirst && n) $("[aria-invalid=true]")?.focus();
}

// ============================================================================ 03 run & review
function viewRun() {
  const c = S.confirmed || S.lastConfirmed;
  const running = S.run?.status === "running";
  const o = S.opts;
  $("#view").innerHTML = stepHead("Run the agents", `A LangGraph supervisor runs each step. The validation gate sends
      undersized servers to the Repair Agent and everything else that fails to you; only a plan that passes is exported.`) + `
    <div class="grid2">
      <section class="card" aria-label="Configuration and options">
        <h4>Confirmed configuration</h4>
        ${c ? `<dl class="kv"><dt>Inventory</dt><dd>${esc(S.ds.label)} · ${fmtN(S.ds.servers)} servers</dd>
          <dt>Wave limit</dt><dd>${fmtN(c.max_transfer_gb)} GB</dd><dt>Target</dt><dd>${esc(c.target_cloud)} · us-east-1</dd>
          <dt>Early apps</dt><dd>${c.early_app_names.length ? c.early_app_names.map(esc).join(", ") : "none"}</dd>
          <dt>Early servers</dt><dd>${c.early_server_ids.length ? c.early_server_ids.map(esc).join(", ") : "none"}</dd>
          <dt>CSV flags</dt><dd>${c.honor_early_migration_flags ? "honored" : "ignored"}</dd>
          <dt>Pilot wave</dt><dd>${c.pilot_wave ? `yes · up to ${fmtN(c.pilot_max_servers)} servers, ${fmtN(c.pilot_max_gb)} GB` : "no"}</dd></dl>`
          : `<p class="small muted" style="margin-top:8px">Confirm a configuration first.</p>`}
        <div style="margin-top:18px">
          <label class="switch"><input type="checkbox" id="o-llm" ${o.use_llm && S.model ? "checked" : ""} ${S.model ? "" : "disabled"}>
            <span class="s-text"><b>Use LLM agents</b><span>Off runs every agent's deterministic fallback.</span></span></label>
          <label class="switch"><input type="checkbox" id="o-repair" ${o.repair ? "checked" : ""}>
            <span class="s-text"><b>Repair Agent</b><span>Resizes servers the sizing matrix made too small.</span></span></label>
          <label class="switch"><input type="checkbox" id="o-explain" ${o.explain ? "checked" : ""}>
            <span class="s-text"><b>Wave explanations</b><span>Every number and name is checked against the plan.</span></span></label>
          <label class="switch"><input type="checkbox" id="o-same" ${o.same_wave ? "checked" : ""}>
            <span class="s-text"><b>Allow dependent servers in one wave</b><span>Off reproduces the prototype's strict ordering.</span></span></label>
        </div>
        ${S.model ? `<div style="margin-top:12px">${modelSelect("run-model")}</div>` : ""}
        <div class="row" style="margin-top:18px">
          <button class="btn btn-primary" type="button" id="start" ${running || !S.confirmed ? "disabled" : ""}>${running
            ? '<span class="spin"></span>Running…' : S.runId ? "Run again" : "Run the planner"}</button>
          <button class="btn" type="button" data-go="constraints">Edit constraints</button>
        </div>
      </section>
      <section class="card" aria-label="Run progress">
        <div class="row" style="justify-content:space-between"><h4>Progress</h4><span class="status-pill" id="run-pill">not started</span></div>
        <div class="small muted mono" id="run-meta" style="margin-top:4px"></div>
        <div class="progress" role="progressbar" aria-label="Run progress" aria-valuemin="0" aria-valuemax="100" id="pbar-wrap"><i id="pbar"></i></div>
        <ol class="log" id="timeline"><li><span class="i">—</span><span class="small muted">Not started yet.</span><span></span></li></ol>
      </section>
    </div>
    <div id="review" class="mt"></div><div id="run-done" class="mt"></div>`;
  ["llm", "repair", "explain", "same"].forEach((k) => {
    const el = $("#o-" + k);
    el.onchange = () => { S.opts[{ llm: "use_llm", same: "same_wave" }[k] || k] = el.checked; };
  });
  bindModelSelect("run-model");
  $("#start").onclick = startRun;
  renderRunState();
}
VIEWS.run = viewRun;

async function startRun() {
  const btn = $("#start"); btn.disabled = true; btn.innerHTML = '<span class="spin"></span>Starting…';
  const options = { use_llm: S.opts.use_llm && !!S.model, repair: S.opts.repair, explain: S.opts.explain, same_wave: S.opts.same_wave };
  try {
    const r = await api("runs", { method: "POST", body: { dataset_id: S.dsId, config: S.confirmed, options, model: S.model,
      chat_session_id: S.chat.sid } });
    S.lastConfirmed = S.confirmed; S.lastRunOpts = options;
    Object.assign(S, { runId: r.run_id, run: { status: "running" }, events: [], plan: null, trace: null, qa: [], graphApps: null, auditKinds: null });
    renderTabs(); viewRun(); startPoll();
  } catch (e) {
    if (!(e instanceof AuthCancelled)) toast(e.message, true);
    btn.disabled = false; btn.textContent = "Run the planner";
  }
}

const NEXT = { discover: "build_graph", build_graph: "size_and_price", size_and_price: "assess_risk", assess_risk: "plan_waves",
  plan_waves: "validate", repair: "reprice", reprice: "validate", draft_review: "human_review", human_review: "validate", explain: "finalize" };
function upcoming(ev) {
  if (!ev) return "discover";
  if (ev.node === "validate") return /^0 blocking/.test(ev.progress || "") ? "explain" : "repair";
  return NEXT[ev.node] || ev.node;
}

function startPoll() {
  stopPoll();
  const tick = async () => {
    if (!S.runId) return;
    try {
      const r = await api(`runs/${S.runId}?since=${S.events.length}`);
      S.events.push(...r.events); S.run = r;
      if (S.view === "run") renderRunState();
      if (r.status === "running") {
        activity("busy", { node: upcoming(S.events[S.events.length - 1]) });
        S.poll = setTimeout(tick, 1200);
        return;
      }
      if (r.status === "review") activity("review");
      if (r.status === "done") {
        await loadResults();
        activity("done", { text: S.plan?.summary?.passed ? "Plan validated. Waves are go." : "Run finished, but the plan is blocked." });
      }
      if (r.status === "error") { activity("error"); toast("Run failed: " + r.error, true); }
      if (S.view === "run") viewRun();
      renderTabs();
    } catch (e) { if (!(e instanceof AuthCancelled)) toast(e.message, true); S.poll = setTimeout(tick, 3000); }
  };
  tick();
}
function stopPoll() { clearTimeout(S.poll); S.poll = null; }

async function loadResults() {
  try { [S.plan, S.trace] = await Promise.all([api(`runs/${S.runId}/plan`), api(`runs/${S.runId}/trace`)]); }
  catch (e) { if (!(e instanceof AuthCancelled)) toast(e.message, true); }
}

const NODE_KIND = { repair: "agent", draft_review: "agent", explain: "agent", human_review: "you" };
const ACTION_HELP = {
  approve_exception: "keeps the indivisible group together in one over-limit wave",
  reject_plan: "stops the run; nothing is exported",
  acknowledge: "plans with the data as it is",
  exclude_server: "drops the server from this plan and re-plans",
};
const EXPECTED_STEPS = 13;

function renderRunState() {
  const tl = $("#timeline");
  if (!tl || !S.runId) return;
  const r = S.run || {};
  $("#run-meta").textContent = `${S.runId}${r.elapsed_sec ? " · " + fmtN(r.elapsed_sec, 0) + " s" : ""} · ${r.model ? modelName(r.model) : "rules only"}`;
  const pctDone = r.status === "done" ? 100 : Math.min(95, (S.events.length / EXPECTED_STEPS) * 100);
  $("#pbar").style.width = pctDone + "%";
  $("#pbar-wrap").setAttribute("aria-valuenow", String(Math.round(pctDone)));
  const pill = $("#run-pill");
  const st = { running: ["run", "running"], review: ["warn", "waiting on you"], error: ["bad", "error"],
    done: S.run?.summary?.passed === false ? ["bad", "blocked"] : ["ok", "passed"] }[r.status] || ["", "not started"];
  pill.className = "status-pill " + st[0]; pill.textContent = st[1];
  const items = S.events.map((ev, i) => {
    const kind = ev.status === "waiting" ? "you" : NODE_KIND[ev.node] || "tool";
    return `<li><span class="i">${pad2(i + 1)}</span><span><b>${esc(ev.label)}</b><div class="p">${esc(ev.progress)}</div></span>
      <span class="kind ${kind === "agent" ? "agent" : kind === "you" ? "you" : ""}">${kind === "agent" ? "agent" : kind === "you" ? "you" : "tool"}</span></li>`;
  });
  if (r.status === "running") items.push(`<li><span class="i"><span class="spin"></span></span><span><b>Working</b><div class="p">next step in progress</div></span><span></span></li>`);
  if (r.status === "error") items.push(`<li><span class="i">!</span><span><b>Error</b><div class="p">${esc(r.error)}</div></span><span class="kind err">error</span></li>`);
  tl.innerHTML = items.join("") || `<li><span class="i"><span class="spin"></span></span><span><b>Starting</b></span><span></span></li>`;
  renderReview(); renderDone();
}

function renderReview() {
  const box = $("#review");
  if (!box) return;
  const rv = S.run?.status === "review" ? S.run.review : null;
  if (!rv) { box.innerHTML = ""; return; }
  box.innerHTML = `<section class="card" aria-label="Your review">
    <div class="row" style="justify-content:space-between"><h4>Your review · ${rv.items.length} item${rv.items.length > 1 ? "s" : ""}</h4>
      <span class="small muted">The agent's recommendation is preselected</span></div>
    <p class="sub">Code decided which issues need a person and which actions are allowed. The Review Agent drafted a summary
      and a recommendation. You decide.</p>
    <p class="action-help">${[...new Set(rv.items.flatMap((it) => it.allowed_actions))].map((a) =>
      `<b>${esc(a.replace(/_/g, " "))}</b> ${esc(ACTION_HELP[a] || "")}`).join(" · ")}</p>
    ${rv.items.map((it) => `<div class="review-item" data-item="${esc(it.id)}">
      <h5>${esc(it.title)}</h5><p>${md(it.summary || "")}</p>
      ${it.suggestion ? `<p><b>Suggestion:</b> ${md(it.suggestion)} <span class="muted small">(drafted by ${esc(it.drafted_by || "agent")})</span></p>` : ""}
      <div class="seg" role="radiogroup" aria-label="Decision for ${esc(it.title)}">${it.allowed_actions.map((a) =>
        `<label data-tip="${esc(ACTION_HELP[a] || a)}"><input type="radio" name="d-${esc(it.id)}" value="${esc(a)}" ${a === it.recommended_action ? "checked" : ""}><span>${esc(a.replace(/_/g, " "))}${a === it.recommended_action ? " · recommended" : ""}</span></label>`).join("")}</div>
      <label class="vh" for="c-${esc(it.id)}">Comment</label>
      <input class="input" id="c-${esc(it.id)}" placeholder="Comment (optional)" data-comment maxlength="500"></div>`).join("")}
    <div class="actions-end"><button class="btn" type="button" id="accept-all">Accept all recommendations</button>
      <button class="btn btn-primary" type="button" id="submit-review">Submit decisions</button></div></section>`;
  const submit = async () => {
    const decisions = {};
    $$("[data-item]").forEach((el) => {
      const sel = $("input[type=radio]:checked", el);
      decisions[el.dataset.item] = { action: sel ? sel.value : "", comment: $("[data-comment]", el).value };
    });
    $("#submit-review").disabled = true; $("#accept-all").disabled = true;
    try {
      await api(`runs/${S.runId}/review`, { method: "POST", body: { decisions } });
      S.run.status = "running"; S.run.review = null; renderRunState(); startPoll();
    } catch (e) { if (!(e instanceof AuthCancelled)) toast(e.message, true); $("#submit-review").disabled = false; $("#accept-all").disabled = false; }
  };
  $("#submit-review").onclick = submit;
  $("#accept-all").onclick = () => {
    rv.items.forEach((it) => {
      const r = $(`[data-item="${CSS.escape(it.id)}"] input[value="${CSS.escape(it.recommended_action || "")}"]`);
      if (r) r.checked = true;
    });
    submit();
  };
}

function renderDone() {
  const box = $("#run-done");
  if (!box) return;
  const sm = S.run?.summary;
  if (S.run?.status !== "done" || !sm) { box.innerHTML = ""; return; }
  const m = sm.metrics, f = sm.finops || {};
  box.innerHTML = `<section class="card done-card${sm.passed ? "" : " bad"}">
    <div class="row" style="justify-content:space-between"><div><h4>${sm.passed ? "The plan passed validation" : "The plan is blocked"}</h4>
      <p class="small muted" style="margin-top:4px">${esc(sm.stop_reason || "Ready for your approval.")}</p></div>
      <button class="btn btn-primary" type="button" id="open-plan">Open the plan</button></div>
    <div class="specs" style="margin:16px 0 0">${spec(m.wave_count, "waves")}
      ${spec(`${m.dependency_edges - m.cross_wave_edges}/${m.dependency_edges}`, "dependencies kept together")}
      ${spec(pct(m.early_satisfied_pct), "early requests on time")}
      ${spec(fmtUSD(f.total_aws_monthly), "est. AWS compute / month", f.total_current_monthly ? `today ${fmtUSD(f.total_current_monthly)}` : "")}</div>
  </section>`;
  $("#open-plan").onclick = async () => { if (!S.plan) await loadResults(); go("plan", { scroll: true }); };
}

// ============================================================================ 04 plan
function viewPlan() {
  const P = S.plan, m = P.summary.metrics, f = P.summary.finops || {};
  const kept = m.dependency_edges - m.cross_wave_edges;
  $("#view").innerHTML = stepHead("Migration plan", `${esc(S.ds.label)} · ${fmtN(S.ds.servers)} servers in ${m.wave_count} waves ·
      ${fmtN(P.limit_gb)} GB per wave · <span style="white-space:nowrap">graph engine ${esc(P.summary.engine || "")}</span>`,
      P.approved ? `<span class="status-pill ok">approved ${esc(P.approved.at)}</span>`
        : `<button class="btn btn-primary" type="button" id="approve" ${P.summary.passed ? "" : "disabled"}>Approve plan</button>`) + `
    ${P.summary.passed ? "" : `<div class="notice" style="margin:0 0 18px">This plan is blocked${P.summary.stop_reason ? ": " + esc(P.summary.stop_reason) : ""}.
      Nothing can be approved. Run again with different review decisions or constraints.</div>`}
    <div class="specs">
      ${spec(m.wave_count, "waves")}
      ${spec(`${kept}/${m.dependency_edges}`, "dependencies kept in one wave")}
      ${spec(pct(m.utilization_pct), "average wave utilization")}
      ${spec(pct(m.early_satisfied_pct), "early requests on time")}
      ${spec(fmtUSD(f.total_aws_monthly), "est. AWS compute / month", f.total_current_monthly ? `today ${fmtUSD(f.total_current_monthly)}` : "")}
      ${spec(P.summary.passed ? "passed" : "blocked", "validation", `${fmtN(m.undersized)} undersized`)}
    </div>
    <section class="card" aria-label="Transfer volume per wave">
      <div class="row" style="justify-content:space-between;margin-bottom:10px"><h4>Transfer volume per wave</h4>
        <div class="legend"><span><i class="s1"></i>within limit</span><span><i class="crit"></i>${P.summary.passed ? "over limit, approved exception" : "over limit"}</span>
          <span><i class="lim"></i>${fmtN(P.limit_gb)} GB limit</span></div></div>
      <div id="wave-chart"></div>
    </section>
    <div class="grid2 mt">
      <section class="card" aria-label="Wave explanations"><h4>Why each wave looks the way it does</h4>
        <p class="sub">Written by the Wave Explainer; every number and name is checked against the plan.</p>
        <div class="waves">${P.waves.map((w) => `<details class="wave${w.over_limit ? " over" : ""}">
          <summary><span class="w">Wave ${w.wave}</span><span class="mid"><span class="apps">${w.apps.map(esc).join(", ")}</span>
            <span class="bar"><i style="width:${Math.min(100, (w.gb / P.limit_gb) * 100)}%"></i></span></span>
            <span class="meta">${w.servers} srv · ${fmtGB(w.gb)}${w.pilot ? '<span class="flag">pilot</span>' : ""}${w.early ? '<span class="flag">early</span>' : ""}${w.over_limit ? '<span class="flag over">over limit</span>' : ""}</span></summary>
          <div class="body">${md(w.explanation || (S.lastRunOpts?.explain === false ? "Explanations were turned off for this run."
            : "No explanation: the run stopped before the explainers ran."))}
            <div class="small muted">${w.high_risk} high-risk server${w.high_risk === 1 ? "" : "s"} · est. ${fmtUSD(w.aws_monthly)}/month · source: ${esc(w.explanation_source || "—")}</div></div>
        </details>`).join("")}</div></section>
      <section class="card" aria-label="Cost and risk"><h4>Cost and risk</h4>
        <p class="sub">${esc(f.disclaimer || "")}</p>
        <div id="risk-chart"></div>
        <div class="downloads"><a class="btn btn-sm" href="${fileUrl("plan.csv")}">plan.csv</a>
          <a class="btn btn-sm" href="${fileUrl("explanations.md")}">explanations.md</a>
          <a class="btn btn-sm" href="${fileUrl("run_log.json")}">run_log.json</a>
          <a class="btn btn-sm" href="${fileUrl("validation_report.json")}">validation_report.json</a></div></section>
    </div>
    <section class="card mt" aria-label="Server plan">
      <div class="row" style="justify-content:space-between;margin-bottom:12px"><h4>Server plan</h4>
        <div class="filters">
          <label class="vh" for="t-q">Search servers</label><input class="input q" id="t-q" type="search" placeholder="Search host, app, OS…" value="${esc(S.table.q)}">
          <label class="vh" for="t-wave">Wave</label><select class="input" id="t-wave"><option value="">All waves</option>${P.waves.map((w) => `<option ${String(w.wave) === S.table.wave ? "selected" : ""}>${w.wave}</option>`).join("")}</select>
          <label class="vh" for="t-risk">Risk</label><select class="input" id="t-risk"><option value="">All risk</option>${["High", "Medium", "Low"].map((r) => `<option ${r === S.table.risk ? "selected" : ""}>${r}</option>`).join("")}</select>
        </div></div>
      <div class="table-wrap" id="t-wrap"></div><div class="small muted" id="t-count" style="margin-top:8px"></div>
    </section>`;
  drawWaveChart(); drawRisk(); renderTable();
  $("#t-q").oninput = (e) => { S.table.q = e.target.value; renderTable(); };
  $("#t-wave").onchange = (e) => { S.table.wave = e.target.value; renderTable(); };
  $("#t-risk").onchange = (e) => { S.table.risk = e.target.value; renderTable(); };
  const ap = $("#approve");
  if (ap) ap.onclick = async () => {
    try { S.plan.approved = await api(`runs/${S.runId}/approve`, { method: "POST" }); toast("Plan approved and logged"); viewPlan(); }
    catch (e) { if (!(e instanceof AuthCancelled)) toast(e.message, true); }
  };
}
VIEWS.plan = viewPlan;

const fileUrl = (n) => `api/runs/${encodeURIComponent(S.runId)}/files/${n}${S.code ? "?code=" + encodeURIComponent(S.code) : ""}`;

function barPath(x, y, w, h, r = 3) {
  if (h <= 0) return "";
  r = Math.min(r, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

function drawWaveChart() {
  const P = S.plan, el = $("#wave-chart");
  if (!el) return;
  const W = Math.max(300, el.clientWidth || 800), H = 260, l = 56, r = 8, t = 22, b = 30;
  const pw = W - l - r, ph = H - t - b, n = P.waves.length;
  const maxGb = Math.max(...P.waves.map((w) => w.gb), P.limit_gb);
  const cap = maxGb > P.limit_gb * 2.5 ? P.limit_gb * 2 : maxGb * 1.08;
  const slot = pw / n, bw = Math.max(4, Math.min(40, slot - Math.max(2, slot * 0.3)));
  const y = (v) => t + ph * (1 - Math.min(v, cap) / cap);
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Transfer volume per wave; ${P.waves.filter((w) => w.over_limit).length} waves over the limit">`;
  for (let i = 0; i <= 4; i++) {
    const v = (cap / 4) * i, yy = y(v);
    s += `<line class="${i ? "gl" : "gl0"}" x1="${l}" x2="${W - r}" y1="${yy}" y2="${yy}"/><text class="ax" x="${l - 8}" y="${yy + 4}" text-anchor="end">${fmtGB(v)}</text>`;
  }
  P.waves.forEach((w, i) => {
    const x = l + i * slot + (slot - bw) / 2, yy = y(w.gb), h = t + ph - yy;
    const tip = `<b>Wave ${w.wave}</b><br>${w.servers} servers · ${fmtGB(w.gb)}<br>${esc(w.apps.slice(0, 5).join(", "))}${w.apps.length > 5 ? "…" : ""}${w.over_limit ? `<br>Over the limit: an indivisible group${P.summary.passed ? ", approved as an exception" : ""}` : ""}`;
    s += `<rect x="${l + i * slot}" y="${t}" width="${slot}" height="${ph}" fill="transparent" data-tip="${esc(tip)}"/>`;
    s += `<path class="bar${w.over_limit ? " over" : ""}" d="${barPath(x, yy, bw, h)}" pointer-events="none"/>`;
    if (w.gb > cap) s += `<text class="strong" x="${x + bw / 2}" y="${yy - 6}" text-anchor="middle">${fmtGB(w.gb)} ↑</text><path class="brk" d="M${x - 2},${yy + 14} l${bw / 2 + 2},-5 l${bw / 2 + 2},5"/>`;
    if (n <= 40 || i % Math.ceil(n / 40) === 0) s += `<text class="ax" x="${l + i * slot + slot / 2}" y="${H - 10}" text-anchor="middle">${w.wave}</text>`;
  });
  s += `<line class="limit" x1="${l}" x2="${W - r}" y1="${y(P.limit_gb)}" y2="${y(P.limit_gb)}" pointer-events="none"/></svg>`;
  el.innerHTML = s;
}

function drawRisk() {
  const P = S.plan, el = $("#risk-chart");
  const counts = { High: 0, Medium: 0, Low: 0 };
  P.servers.forEach((s) => { if (s.Wave_ID != null && counts[s.Risk_Level] != null) counts[s.Risk_Level]++; });
  const total = counts.High + counts.Medium + counts.Low || 1;
  const f = P.summary.finops || {};
  let html = `<p class="small muted" style="margin-bottom:6px">Servers by risk level. The weighted score covers OS end-of-life,
    compliance tags, inbound dependencies, cycles, data size and missing data.</p>`;
  html += ["High", "Medium", "Low"].map((k) => `<div class="meter-row" data-tip="${k} risk: ${counts[k]} servers"><span><span class="rdot rk-${k}"></span>${k}</span>
    <span class="meter"><i class="rk-${k}" style="width:${(counts[k] / total) * 100}%"></i></span><b>${counts[k]}</b></div>`).join("");
  if (f.total_current_monthly) {
    const a = Math.min(1, f.total_aws_monthly / f.total_current_monthly);
    html += `<p class="small muted" style="margin:16px 0 6px">Monthly compute cost (estimate)</p>
      <div class="meter-row"><span>Today</span><span class="meter"><i class="m-muted" style="width:100%"></i></span><b>${fmtUSD(f.total_current_monthly)}</b></div>
      <div class="meter-row"><span>AWS plan</span><span class="meter"><i class="m-s1" style="width:${a * 100}%"></i></span><b>${fmtUSD(f.total_aws_monthly)}</b></div>`;
  }
  el.innerHTML = html;
}

const TCOLS = [["Wave_ID", "Wave", 1], ["Hostname", "Host"], ["App_Name", "Application"], ["OS_Version", "OS"], ["Target_Size", "AWS size"],
  ["AWS_Monthly_Cost", "$ / month", 1], ["Risk_Level", "Risk"], ["Transfer_GB", "GB", 1], ["Inbound_Degree", "Callers", 1]];
function renderTable() {
  const T = S.table, q = T.q.trim().toLowerCase();
  let rows = S.plan.servers.filter((s) => s.Wave_ID != null);
  if (T.wave !== "") rows = rows.filter((s) => String(s.Wave_ID) === T.wave);
  if (T.risk) rows = rows.filter((s) => s.Risk_Level === T.risk);
  if (q) rows = rows.filter((s) => [s.Hostname, s.App_Name, s.OS_Version, s.Server_ID, s.Target_Size].join(" ").toLowerCase().includes(q));
  rows.sort((a, b) => { const x = a[T.sort], y = b[T.sort]; return (x > y ? 1 : x < y ? -1 : 0) * T.dir; });
  $("#t-wrap").innerHTML = `<table class="tbl"><thead><tr>${TCOLS.map(([k, l, isNum]) =>
    `<th data-sort="${k}" class="${isNum ? "num" : ""}" aria-sort="${T.sort === k ? (T.dir > 0 ? "ascending" : "descending") : "none"}">${l}${T.sort === k ? (T.dir > 0 ? " ↑" : " ↓") : ""}</th>`).join("")}</tr></thead>
    <tbody>${rows.slice(0, 600).map((s) => `<tr>
      <td class="num mono">${s.Wave_ID}${s.Pilot ? " · pilot" : ""}</td>
      <td data-tip="${esc(s.Server_ID)}${s.License_Note ? "<br>" + esc(s.License_Note) : ""}"><b>${esc(s.Hostname)}</b></td><td>${esc(s.App_Name)}</td><td>${esc(s.OS_Version)}</td>
      <td class="mono">${esc(s.Target_Size)}${s.Size_Source && !/matrix/i.test(s.Size_Source) ? ` <span class="flag" data-tip="Resized by ${esc(s.Size_Source)}: the sizing matrix picked an instance too small for this server">resized</span>` : ""}</td>
      <td class="num mono">${fmtN(s.AWS_Monthly_Cost)}</td>
      <td data-tip="${esc(s.Risk_Explanation || (s.Risk_Factor_Codes || []).join(", "))}"><span class="rdot rk-${esc(s.Risk_Level)}"></span>${esc(s.Risk_Level)}</td>
      <td class="num mono">${fmtN(s.Transfer_GB)}</td><td class="num mono">${fmtN(s.Inbound_Degree)}</td></tr>`).join("")}</tbody></table>`;
  $("#t-count").textContent = `${rows.length} servers${rows.length > 600 ? " (first 600 shown)" : ""} · hover a risk level for the explanation`;
  $$("#t-wrap th").forEach((th) => (th.onclick = () => { const k = th.dataset.sort; T.dir = T.sort === k ? -T.dir : 1; T.sort = k; renderTable(); }));
}

// ============================================================================ 05 dependency map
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
  $("#view").innerHTML = stepHead("Dependency map", `Columns are waves. Grey links stay inside a wave; orange links are
      dependencies split across waves, drawn caller to callee (a caller never moves before what it calls). Hover a server for details.`) + `
    <section class="card">
      <div class="row" style="justify-content:space-between"><span class="small"><b>Applications shown</b>
        <span class="muted mono">${S.graphApps.length}/${apps.length}</span></span>
        <div class="row"><button class="btn btn-sm" type="button" id="g-all">Show all</button><button class="btn btn-sm" type="button" id="g-none">Clear</button></div></div>
      <div class="chip-row">${apps.map((a) => `<button class="chip-toggle" type="button" data-app="${esc(a)}" aria-pressed="${S.graphApps.includes(a)}">${esc(a)}</button>`).join("")}</div>
      <div class="legend" style="margin-top:12px"><span><i class="round rk-High"></i>high risk</span><span><i class="round rk-Medium"></i>medium</span>
        <span><i class="round rk-Low"></i>low</span><span><i class="s2"></i>split dependency</span></div>
      <div class="graph-wrap" id="graph"></div>
    </section>`;
  $$("[data-app]").forEach((b) => (b.onclick = () => {
    const a = b.dataset.app;
    S.graphApps = S.graphApps.includes(a) ? S.graphApps.filter((x) => x !== a) : [...S.graphApps, a];
    viewGraph();
  }));
  $("#g-all").onclick = () => { S.graphApps = apps; viewGraph(); };
  $("#g-none").onclick = () => { S.graphApps = []; viewGraph(); };
  drawGraph(servers, byId);
}
VIEWS.graph = viewGraph;

function drawGraph(servers, byId) {
  const P = S.plan, show = new Set(S.graphApps);
  const nodes = servers.filter((s) => show.has(s.App_Name));
  const ids = new Set(nodes.map((s) => s.Server_ID));
  P.edges.forEach((e) => { if (ids.has(e.src) && byId[e.dst] && !ids.has(e.dst)) { ids.add(e.dst); nodes.push(byId[e.dst]); } });
  const g = $("#graph");
  if (!nodes.length) { g.innerHTML = `<div class="empty">Pick at least one application.</div>`; return; }
  if (nodes.length > 400) { g.innerHTML = `<div class="empty">Too many servers to draw clearly (${nodes.length}). Pick fewer applications.</div>`; return; }
  const waves = [...new Set(nodes.map((s) => s.Wave_ID))].sort((a, b) => a - b);
  const colW = 178, rowH = 30, top = 46, left = 16;
  const pos = {};
  let maxRows = 0;
  waves.forEach((w, ci) => {
    const col = nodes.filter((s) => s.Wave_ID === w).sort((a, b) => (a.App_Name + a.Hostname).localeCompare(b.App_Name + b.Hostname));
    maxRows = Math.max(maxRows, col.length);
    col.forEach((s, ri) => (pos[s.Server_ID] = { x: left + ci * colW + 18, y: top + ri * rowH + 14 }));
  });
  const W = left * 2 + waves.length * colW, H = top + maxRows * rowH + 20;
  let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="display:block" role="img" aria-label="Dependency map: ${nodes.length} servers in ${waves.length} waves">`;
  waves.forEach((w, ci) => {
    s += `<rect class="gcol${ci % 2 ? " alt" : ""}" x="${left + ci * colW + 4}" y="6" width="${colW - 12}" height="${H - 12}" rx="8"/>
      <text class="gwave" x="${left + ci * colW + 16}" y="30">Wave ${w}</text>`;
  });
  P.edges.forEach((e) => {
    const a = pos[e.src], b = pos[e.dst];
    if (!a || !b) return;
    const cut = byId[e.src].Wave_ID !== byId[e.dst].Wave_ID, mx = (a.x + b.x) / 2;
    const d = a.x === b.x ? `M${a.x},${a.y} C${a.x - 40},${a.y} ${b.x - 40},${b.y} ${b.x},${b.y}` : `M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}`;
    s += `<path class="gedge${cut ? " cut" : ""}" d="${d}" data-edge="${esc(e.src)}|${esc(e.dst)}"/>`;
  });
  Object.entries(pos).forEach(([id, p]) => {
    const n = byId[id];
    const tip = `<b>${esc(n.Hostname)}</b> (${esc(id)})<br>${esc(n.App_Name)} · wave ${n.Wave_ID}<br>${esc(n.OS_Version)} → ${esc(n.Target_Size)}<br>${esc(n.Risk_Level)} risk · ${fmtGB(n.Transfer_GB)}`;
    s += `<g class="gnode" data-tip="${esc(tip)}" data-node="${esc(id)}"><circle class="rk-${esc(n.Risk_Level)}" cx="${p.x}" cy="${p.y}" r="6.5"/>
      <text x="${p.x + 12}" y="${p.y + 4}">${esc(String(n.Hostname).slice(0, 18))}</text></g>`;
  });
  g.innerHTML = s + "</svg>";
  $$("[data-node]", g).forEach((node) => {
    node.onmouseenter = () => $$("[data-edge]", g).forEach((p) => {
      const [a, b] = p.dataset.edge.split("|"), on = a === node.dataset.node || b === node.dataset.node;
      p.style.opacity = on ? 1 : 0.12;
    });
    node.onmouseleave = () => $$("[data-edge]", g).forEach((p) => (p.style.opacity = ""));
  });
}

// ============================================================================ 06 ask the plan
function viewAsk() {
  const host = S.plan.servers.find((s) => (s.Inbound_Degree || 0) > 1) || S.plan.servers[0];
  const ex = [`Which servers depend on ${host.Hostname}?`, "Which high-risk servers are in wave 1?", "How many servers are in wave 0?",
    "Which applications have servers with an end-of-life OS?", "What is the total AWS monthly cost of wave 2?"];
  $("#view").innerHTML = stepHead("Ask the plan", `The Q&amp;A agent writes a read-only query (Cypher on Neo4j, or SQL when
      Neo4j is off), runs it, rewrites it if the database rejects it, and answers only from the rows that come back.`) + `
    <section class="card">
      <div class="examples" style="padding:0 0 12px">${ex.map((q) => `<button class="example" type="button" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>
      <form class="row" id="ask-form" style="flex-wrap:nowrap"><label class="vh" for="ask-in">Question</label>
        <input class="input" id="ask-in" placeholder="Ask anything about this plan…" maxlength="500" autocomplete="off" ${S.model ? "" : "disabled"}>
        <button class="btn btn-primary" id="ask-btn" ${S.model ? "" : "disabled"}>Ask</button></form>
      ${S.model ? "" : `<div class="notice">Needs an LLM; this server runs in rule-only mode.</div>`}
    </section>
    <div class="answers" id="answers" aria-live="polite"></div>`;
  renderAnswers();
  $("#ask-form").onsubmit = (e) => { e.preventDefault(); ask($("#ask-in").value); };
  $$("[data-q]").forEach((b) => (b.onclick = () => ask(b.dataset.q)));
}
VIEWS.ask = viewAsk;

function renderAnswers() {
  const box = $("#answers");
  if (!box) return;
  box.innerHTML = (S.qaBusy ? `<div class="answer"><span class="typing"><i></i><i></i><i></i></span><span class="small muted">querying the plan…</span></div>` : "")
    + S.qa.slice().reverse().map((r) => {
      const cols = r.rows && r.rows.length ? Object.keys(r.rows[0]) : [];
      return `<article class="answer"><div class="q">${esc(r.question)}</div><div class="a">${md(r.answer || "(no answer) " + (r.error || ""))}</div>
        <div class="row small muted" style="margin-top:8px"><span class="status-pill ${r.engine === "error" ? "bad" : "ok"}">${esc(r.engine)}</span>
          <span class="mono">${r.attempts} quer${r.attempts === 1 ? "y" : "ies"} · ${r.query_errors} self-corrected · ${fmtN(r.latency_ms / 1000, 1)} s</span></div>
        <details><summary>Show the query and rows</summary>
          <pre class="code">${esc(r.cypher || "")}</pre>
          ${cols.length ? `<div class="table-wrap" style="max-height:260px"><table class="tbl"><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
          <tbody>${r.rows.slice(0, 50).map((row) => `<tr>${cols.map((c) => `<td class="mono">${esc(typeof row[c] === "object" ? JSON.stringify(row[c]) : row[c])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
            : `<p class="small muted">No rows.</p>`}
        </details></article>`;
    }).join("");
}

async function ask(q) {
  q = (q || "").trim();
  if (!q || S.qaBusy) return;
  S.qaBusy = true; renderAnswers();
  const inp = $("#ask-in"); if (inp) inp.value = "";
  activity("busy", { text: "Querying the plan graph, read-only…" });
  try { S.qa.push(await api(`runs/${S.runId}/ask`, { method: "POST", body: { question: q, model: S.model } })); }
  catch (e) { S.qa.push({ question: q, answer: "", error: e.message, attempts: 0, query_errors: 0, latency_ms: 0, engine: "error", rows: [] }); }
  S.qaBusy = false;
  activity("idle");
  if (S.view === "ask") renderAnswers();
}

// ============================================================================ 07 audit
async function viewAudit() {
  $("#view").innerHTML = stepHead("Audit trail", "Loading the trace…");
  if (S.runId) { try { S.trace = await api(`runs/${S.runId}/trace`); } catch (e) { if (!(e instanceof AuthCancelled)) toast(e.message, true); } }
  if (S.view !== "audit") return;
  const T = S.trace;
  if (!T) { $("#view").innerHTML = stepHead("Audit trail", "Run the planner first."); return; }
  const s = T.summary;
  const ver = T.events.filter((e) => e.kind === "verification").length;
  const kinds = [...new Set(T.events.map((e) => e.kind))];
  S.auditKinds = S.auditKinds || new Set(kinds.filter((k) => ["llm", "tool", "verification", "fallback"].includes(k)));
  const maxMs = Math.max(1, ...T.timings.map((t) => t.ms));
  $("#view").innerHTML = stepHead("Audit trail", `Every node, LLM call, tool call, verification and fallback is recorded in
      <code>trace.jsonl</code>, so any decision in the plan can be traced back to the step that made it.`,
      `<a class="btn btn-sm" href="${fileUrl("trace.jsonl")}">Download trace.jsonl</a>`) + `
    <div class="specs">${spec(fmtN(s.llm_calls), "LLM calls")}${spec(fmtN((s.tokens_in || 0) + (s.tokens_out || 0)), "tokens")}
      ${spec(fmtN(s.tool_calls), "tool calls", `${fmtN(s.tool_errors)} rejected or failed`)}${spec(fmtN(ver), "verifier rejections")}
      ${spec(fmtN(s.fallbacks), "fallbacks")}${spec(fmtN((s.llm_latency_ms || 0) / 1000, 1) + " s", "waiting on the LLM")}</div>
    <div class="grid2">
      <section class="card"><h4>Time per step</h4><p class="sub">All rounds included</p>
        ${T.timings.slice().sort((a, b) => b.ms - a.ms).map((t) => `<div class="audit-bar"><span>${esc(t.node)}</span>
          <span><i style="width:${(t.ms / maxMs) * 100}%"></i></span><b>${fmtN(t.ms / 1000, 1)} s</b></div>`).join("")}</section>
      <section class="card flush"><div class="card-head"><div><h4>Agents</h4><span class="small muted">Calls per agent</span></div></div>
        <table class="tbl"><thead><tr><th>Agent</th><th class="num">LLM calls</th><th class="num">Tool calls</th><th class="num">Errors</th></tr></thead><tbody>
        ${Object.entries(s.by_agent || {}).map(([a, v]) => `<tr><td class="mono">${esc(a)}</td><td class="num mono">${v.llm_calls ?? 0}</td>
          <td class="num mono">${v.tool_calls ?? 0}</td><td class="num mono">${(v.llm_errors ?? 0) + (v.tool_errors ?? 0)}</td></tr>`).join("")}
        </tbody></table></section>
    </div>
    <section class="card mt">
      <div class="row" style="justify-content:space-between"><h4>Event log</h4>
        <div class="row" role="group" aria-label="Event kinds">${kinds.map((k) => `<button class="chip-toggle" type="button" data-kind="${esc(k)}" aria-pressed="${S.auditKinds.has(k)}">${esc(k)}</button>`).join("")}</div></div>
      <div class="table-wrap" style="margin-top:12px"><table class="tbl"><thead><tr><th>Kind</th><th>Name</th><th>Agent</th><th>Status</th><th>Model</th><th class="num">ms</th><th>Detail</th></tr></thead><tbody>
      ${T.events.filter((e) => S.auditKinds.has(e.kind)).map((e) => `<tr><td class="mono">${esc(e.kind)}</td><td>${esc(e.name)}</td><td class="mono">${esc(e.agent || "")}</td>
        <td>${e.status && e.status !== "ok" ? `<span class="status-pill bad">${esc(e.status)}</span>` : esc(e.status || "")}</td>
        <td class="mono small">${esc(e.model ? modelName("x:" + e.model).replace(/^x · /, "") : "")}</td>
        <td class="num mono">${fmtN(e.latency_ms)}</td><td class="wrap">${esc(String(e.error || e.reason || e.output || e.input || e.progress || "").slice(0, 220))}</td></tr>`).join("")}
      </tbody></table></div></section>`;
  $$("[data-kind]").forEach((b) => (b.onclick = () => { const k = b.dataset.kind; S.auditKinds.has(k) ? S.auditKinds.delete(k) : S.auditKinds.add(k); viewAudit(); }));
}
VIEWS.audit = viewAudit;

// ============================================================================ page chrome: theme, hero parallax, reveal, photos, mascot
function initTheme() {
  applyTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  $("#theme-toggle").onclick = () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark", true);
}
function applyTheme(t, save = false) {
  document.documentElement.dataset.theme = t;
  if (save) prefs.set("clomap.theme", t);
  $$("img[data-light-src]").forEach((img) => (img.src = t === "dark" ? img.dataset.darkSrc : img.dataset.lightSrc));
  $('meta[name="theme-color"]').setAttribute("content", t === "dark" ? "#000000" : "#f5f5f7");
  $("#theme-toggle").setAttribute("aria-label", t === "dark" ? "Switch to light theme" : "Switch to dark theme");
}

// "+" buttons on the Why CloMap tiles open a detail sheet built from a <template>
function initDetails() {
  const dlg = $("#detail-dialog"), body = $("#detail-body");
  if (!dlg) return;
  $$("[data-detail]").forEach((b) => b.addEventListener("click", () => {
    const tpl = $("#detail-" + b.dataset.detail);
    if (!tpl) return;
    body.replaceChildren(tpl.content.cloneNode(true));
    dlg.showModal();
  }));
  $(".detail-close", dlg).onclick = () => dlg.close();
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });   // click on the backdrop
}

// "How it works" carousel: buttons scroll one card at a time and disable at either end
function initRail() {
  const rail = $("#rail");
  if (!rail) return;
  const btns = $$("[data-rail]");
  const step = () => (rail.querySelector(".step-card")?.getBoundingClientRect().width || 340) + 20;
  const update = () => {
    const max = rail.scrollWidth - rail.clientWidth - 2;
    btns.forEach((b) => (b.disabled = b.dataset.rail === "-1" ? rail.scrollLeft <= 2 : rail.scrollLeft >= max));
  };
  btns.forEach((b) => b.addEventListener("click", () => {
    rail.scrollBy({ left: Number(b.dataset.rail) * step(), behavior: reducedMotion() ? "auto" : "smooth" });
  }));
  rail.addEventListener("scroll", () => requestAnimationFrame(update), { passive: true });
  window.addEventListener("resize", update);
  update();
}

function initParallax() {
  const hero = $(".hero"), layers = $$(".hero-visual .layer");
  if (!hero || !layers.length) return;
  let mx = 0, my = 0, tx = 0, ty = 0, raf = 0;
  const frame = () => {
    raf = 0;
    if (reducedMotion()) { layers.forEach((l) => (l.style.transform = "")); return; }
    const sy = Math.min(window.scrollY, hero.offsetHeight + 200);
    tx += (mx - tx) * 0.09; ty += (my - ty) * 0.09;
    layers.forEach((l) => {
      const d = parseFloat(l.dataset.depth || "0");
      l.style.transform = `translate3d(${(tx * d * 90).toFixed(2)}px, ${(ty * d * 60 - sy * d * 0.2).toFixed(2)}px, 0)`;
    });
    if (Math.abs(mx - tx) > 0.002 || Math.abs(my - ty) > 0.002) raf = requestAnimationFrame(frame);
  };
  const kick = () => { if (!raf) raf = requestAnimationFrame(frame); };
  window.addEventListener("scroll", kick, { passive: true });
  if (window.matchMedia("(pointer: fine)").matches) {
    hero.addEventListener("pointermove", (e) => {
      const r = hero.getBoundingClientRect();
      mx = (e.clientX - r.left) / r.width - 0.5; my = (e.clientY - r.top) / r.height - 0.5; kick();
    });
    hero.addEventListener("pointerleave", () => { mx = 0; my = 0; kick(); });
  }
  kick();
}

function initReveal() {   // CSS scroll-driven animations where supported; IntersectionObserver otherwise
  if (CSS.supports?.("animation-timeline: view()") || reducedMotion() || !("IntersectionObserver" in window)) return;
  document.documentElement.classList.add("js-reveal");
  const io = new IntersectionObserver((entries) => entries.forEach((en) => {
    if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
  }), { rootMargin: "0px 0px -8% 0px" });
  $$(".reveal").forEach((el) => io.observe(el));
}

function initPhotos() {   // a missing team photo falls back to the initials underneath
  $$(".photo img").forEach((img) => {
    const drop = () => img.remove();
    img.addEventListener("error", drop);
    if (img.complete && img.naturalWidth === 0) drop();
  });
}

function initDodo() {
  const dock = $("[data-dodo-home]"), showBtn = $("#dodo-show");
  if (!window.CloMapDodo || !dock) return;
  window.CloMapDodo.mount($("#dodo"));
  const off = prefs.get("clomap.dodo") === "off";
  dock.classList.toggle("dodo-off", off);
  showBtn.hidden = !off;
  document.addEventListener("clomap:dodo", (e) => { showBtn.hidden = !!e.detail?.on; });
  showBtn.onclick = () => { dock.classList.remove("dodo-off"); prefs.set("clomap.dodo", "on"); showBtn.hidden = true; };
}

let resizeT;
window.addEventListener("resize", () => {
  clearTimeout(resizeT);
  resizeT = setTimeout(() => { if (S.view === "plan" && S.plan) drawWaveChart(); }, 200);
});

boot();
