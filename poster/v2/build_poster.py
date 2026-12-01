"""Poster v2 (24 x 36 in, print-ready PDF): the agentic planner as a live web app on AWS.

Superseded by the ASU-styled poster in poster/build_poster.py (v3); kept here unchanged in content.

    venv\\Scripts\\python.exe poster\\v2\\build_poster.py     # -> poster/v2/Group02_Poster_v2.pdf + poster/v2/preview.png

Reuses the v1 poster's illustration, swimlane and charts (poster/v1/build_poster.py, kept unchanged as the
Milestone poster) and adds: real screenshots of the deployed web app, the AWS architecture, Bedrock results,
and QR codes for the live app and the code. Live URL/access code come from deploy/.deploy-state.json.
"""

import base64
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
ASSETS = HERE.parent / "assets"
OUT_HTML, OUT_PDF, OUT_PNG = HERE / "poster.html", HERE / "Group02_Poster_v2.pdf", HERE / "preview.png"

_spec = importlib.util.spec_from_file_location("poster_v1", HERE.parent / "v1" / "build_poster.py")
v1 = importlib.util.module_from_spec(_spec)
sys.modules["poster_v1"] = v1
_spec.loader.exec_module(v1)
icon, mark, esc = v1.icon, v1.mark, v1.esc
P1, B1, B0, GOOD, CRITICAL, INK, INK2, INK3 = v1.P1, v1.B1, v1.B0, v1.GOOD, v1.CRITICAL, v1.INK, v1.INK2, v1.INK3
LLM_C, LLM_F, TOOL_C, TOOL_F = v1.LLM_C, v1.LLM_F, v1.TOOL_C, v1.TOOL_F
AWS = {"cf": "#8c4fff", "ec2": "#ed7100", "bedrock": "#01a88d", "ssm": "#e7157b", "s3": "#7aa116", "cfn": "#c7135f"}


def deploy_state() -> dict:
    p = ROOT / "deploy" / ".deploy-state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def bedrock_runs() -> list[dict]:
    out = []
    for run, label in [("bedrock-novapro-d1", "Nova Pro · Bedrock"), ("bedrock-nova2lite-d1", "Nova 2 Lite · Bedrock")]:
        p = ROOT / "runs" / run / "run_log.json"
        if p.exists():
            L = json.loads(p.read_text(encoding="utf-8"))
            a = L["agent_trace_summary"]
            out.append({"label": label, "sec": L["duration_sec"], "llm": a["llm_calls"], "tokens": a["tokens_in"] + a["tokens_out"],
                        "fallbacks": a["fallbacks"], "valid": L["passed_validation"]})
    return out


def img(name: str) -> str:
    p = ASSETS / name
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode() if p.exists() else ""


def aws_diagram() -> str:
    W, H = 640, 392
    s = [f'<svg width="100%" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI Variable Text, Segoe UI">',
         '<defs><marker id="aw" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
         f'<path d="M0,0 L10,5 L0,10 z" fill="{INK3}"/></marker></defs>']

    def box(x, y, w, h, color, title, sub, fill="#fff"):
        s.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" stroke="{color}" stroke-width="3"/>'
                 f'<rect x="{x}" y="{y}" width="12" height="{h}" rx="6" fill="{color}"/>'
                 f'<text x="{x + 26}" y="{y + 30}" font-family="Bahnschrift" font-weight="700" font-size="22" fill="{INK}">{esc(title)}</text>'
                 f'<text x="{x + 26}" y="{y + 54}" font-size="16.5" fill="{INK2}">{esc(sub)}</text>')

    def arrow(y1, y2, label):
        s.append(f'<line x1="205" y1="{y1}" x2="205" y2="{y2}" stroke="{INK3}" stroke-width="3" marker-end="url(#aw)"/>'
                 f'<text x="218" y="{(y1 + y2) / 2 + 6}" font-size="15.5" font-style="italic" fill="{INK2}">{esc(label)}</text>')

    box(0, 0, 410, 64, INK, "Visitors · phone or laptop", "QR code · access code · rate limits")
    arrow(64, 94, "HTTPS")
    box(0, 96, 410, 64, AWS["cf"], "Amazon CloudFront", "TLS · HTTP/3 · security headers")
    arrow(160, 190, "secret header + firewall")
    s.append(f'<rect x="0" y="192" width="410" height="114" rx="14" fill="#fff7ef" stroke="{AWS["ec2"]}" stroke-width="3"/>'
             f'<rect x="0" y="192" width="12" height="114" rx="6" fill="{AWS["ec2"]}"/>'
             f'<text x="26" y="221" font-family="Bahnschrift" font-weight="700" font-size="22" fill="{INK}">Amazon EC2 · Docker</text>')
    for i, (t, sub) in enumerate([("FastAPI app", "6 agents + tools"), ("Neo4j + GDS", "graph algorithms")]):
        x = 26 + i * 190
        s.append(f'<rect x="{x}" y="234" width="174" height="58" rx="10" fill="#fff" stroke="#f3c29a" stroke-width="2"/>'
                 f'<text x="{x + 12}" y="259" font-family="Bahnschrift" font-weight="700" font-size="18" fill="{INK}">{t}</text>'
                 f'<text x="{x + 12}" y="281" font-size="15" fill="{INK2}">{sub}</text>')
    arrow(306, 326, "IAM role, no keys")
    box(0, 328, 410, 64, AWS["bedrock"], "Amazon Bedrock", "Nova Pro · Nova 2 Lite · Claude")
    for y, c, t, sub in [(96, AWS["ssm"], "SSM Parameter", "Store: secrets"), (192, AWS["s3"], "Amazon S3", "code bundles"),
                         (288, AWS["cfn"], "CloudFormation", "1-cmd deploy")]:
        s.append(f'<line x1="452" y1="{y + 38}" x2="412" y2="{min(max(y + 38, 214), 290)}" stroke="{INK3}" stroke-width="2" stroke-dasharray="5 5"/>'
                 f'<rect x="452" y="{y}" width="188" height="76" rx="12" fill="#fff" stroke="{c}" stroke-width="2.5"/>'
                 f'<rect x="452" y="{y}" width="10" height="76" rx="5" fill="{c}"/>'
                 f'<text x="472" y="{y + 30}" font-family="Bahnschrift" font-weight="700" font-size="18" fill="{INK}">{t}</text>'
                 f'<text x="472" y="{y + 56}" font-size="15.5" fill="{INK2}">{sub}</text>')
    s.append('</svg>')
    return "".join(s)


def browser_frame(src: str, url: str, width: int) -> str:
    return (f'<div class="frame" style="width:{width}px"><div class="bar"><i></i><i></i><i></i><span>🔒 {esc(url)}</span></div>'
            f'<img src="{src}" alt=""></div>')


CSS2 = """
.frame { border-radius: 16px; overflow: hidden; border: 2px solid #d9dcea; box-shadow: 0 10px 30px rgba(16,21,84,.16);
  background: #fff; flex: none; }
.frame .bar { height: 34px; background: #eef0f7; display: flex; align-items: center; gap: 8px; padding: 0 12px; }
.frame .bar i { width: 12px; height: 12px; border-radius: 50%; background: #f87171; } .frame .bar i:nth-child(2) { background: #fbbf24; }
.frame .bar i:nth-child(3) { background: #34d399; }
.frame .bar span { margin-left: 10px; background: #fff; border-radius: 99px; padding: 2px 14px; font: 16px "Segoe UI"; color: #4a4f63; flex: 1; }
.frame img { display: block; width: 100%; }
.phone { width: 232px; border-radius: 32px; background: #0b1026; padding: 11px 9px; box-shadow: 0 10px 30px rgba(16,21,84,.25); flex: none; }
.phone img { display: block; width: 100%; border-radius: 22px; }
.screens { display: flex; gap: 24px; align-items: flex-start; margin-top: 2px; }
.caps { display: flex; flex-direction: column; gap: 16px; flex: 1; min-width: 0; padding-top: 6px; }
.fcap { display: flex; gap: 12px; align-items: flex-start; }
.fcap .ic { width: 48px; height: 48px; border-radius: 14px; flex: none; display: flex; align-items: center; justify-content: center; }
.fcap p { font-size: 21px; line-height: 1.25; margin: 0; } .fcap b { font-family: Bahnschrift; font-size: 23px; }
table.bench { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 20px; }
table.bench th { font: 700 18px Bahnschrift; color: #4a4f63; text-align: right; padding: 3px 5px; border-bottom: 2px solid #e6e8ef; }
table.bench th:first-child, table.bench td:first-child { text-align: left; }
table.bench td { padding: 4px 5px; text-align: right; border-bottom: 1px solid #eef0f5; }
table.bench svg { vertical-align: middle; }
.footer2 { display: grid; grid-template-columns: auto 1.25fr auto 1fr 1.2fr; gap: 24px; align-items: center; color: #fff;
  background: linear-gradient(118deg, #060a1c, #101554 50%, #2a1468); padding: 12px 28px !important; }
.footer2 .qr { background: #fff; border-radius: 14px; padding: 6px; }
.footer2 h3 { font-size: 32px; margin: 0; } .footer2 p { font-size: 20px; color: #dbe2ff; margin: 2px 0 0; overflow-wrap: anywhere; }
.footer2 .code { display: inline-block; margin-top: 6px; background: #22d3c5; color: #06202a; font: 700 21px Bahnschrift;
  padding: 3px 12px; border-radius: 8px; letter-spacing: 1px; }
.footer2 ul { margin: 4px 0 0; padding-left: 22px; } .footer2 li { font-size: 19px; color: #dbe2ff; line-height: 1.3; }
.footer2 .lim h3 { font-size: 26px; }
"""


def build() -> str:
    R = v1.load_results()
    S, qa, ce = R["summary"], R["qa"], R["ce"]
    datasets = ["D1", "D2", "D3_30", "D3_100"]
    valid = {k: [bool(S[f"{d}|{k}"]["valid_plan"]) for d in datasets] for k in ("P1", "B1", "B0")}
    undersized_fixed = sum(S[f"{d}|B1"]["undersized"] for d in datasets)
    b1_early = [S[f"{d}|B1"]["early_satisfied_pct"] for d in datasets]
    asu_sec = S["D1|P1"]["latency_sec"]
    runs = bedrock_runs()
    pro_sec = next((r["sec"] for r in runs if r["label"].startswith("Nova Pro")), 43.1)
    dep = deploy_state()
    url = dep.get("url", "https://<cloudfront-domain>")
    share, code, host = dep.get("share_link", url), dep.get("access_code", ""), url.replace("https://", "")

    def score_row(name, label, col):
        return (f'<tr><td><span class="sw" style="background:{col}"></span>{label}</td>'
                + "".join(f'<td>{mark(ok, 40)}</td>' for ok in valid[name]) + "</tr>")

    bench = "".join(f'<tr><td>{esc(r["label"])}</td><td><b>{r["sec"]:.0f} s</b></td><td>{r["llm"]}</td>'
                    f'<td>{r["tokens"] / 1000:.0f}k</td><td>{r["fallbacks"]}</td><td>{mark(r["valid"], 24)}</td></tr>' for r in runs)
    bench += (f'<tr><td>qwen3-30B · ASU (M2)</td><td>{asu_sec:.0f} s</td><td>{S["D1|P1"]["llm_calls"]}</td><td>–</td><td>–</td>'
              f'<td>{mark(True, 24)}</td></tr>')

    body = f"""
<div class="hero">
  {v1.hero_art()}
  <div class="titleblock">
    <div class="chips"><span class="chip hot">CSE 598 · GROUP 02</span><span class="chip">ARIZONA STATE UNIVERSITY</span>
<span class="chip" style="background:#ff7a3d;border-color:#ff7a3d;color:#1b0b02">● LIVE ON AWS</span></div>
    <h1>Agentic Cloud<br><span class="accent">Migration</span> <span class="accent2">Planner</span></h1>
    <p class="lede">A team of <b>AI agents</b> working with <b>verified tools</b> turns a raw server inventory and one sentence
      of intent into a <b>validated, explained AWS migration plan</b>: a live web app anyone can try.</p>
    <div class="team">Chaitanya Muzumdar<span>•</span>Dhruvik Asmani<span>•</span>Tejas Uttare<span>•</span>Vraj Chaudhari</div>
  </div>
</div>

<div class="stats">
  <div class="stat" style="--c:{P1}"><div class="num">100%</div>
    <div class="cap">early-migration requests placed on time <em>(baselines: 0–{max(b1_early):.0f}%)</em></div></div>
  <div class="stat" style="--c:{GOOD}"><div class="num">4<small> / 4</small></div>
    <div class="cap">datasets meeting every hard requirement <em>(baselines: 0 / 4)</em></div></div>
  <div class="stat" style="--c:#6250d6"><div class="num">{ce['overall_accuracy_pct']:.1f}%</div>
    <div class="cap">of plain-English requests understood <em>(target 85%)</em></div></div>
  <div class="stat" style="--c:{B1}"><div class="num">{qa['P1']['rows_correct_pct']:.1f}%</div>
    <div class="cap">questions answered correctly by “Ask the plan” <em>(baseline {qa['B0-style']['rows_correct_pct']:.1f}%)</em></div></div>
  <div class="stat" style="--c:#01a88d"><div class="num">{pro_sec:.0f}<small> s</small></div>
    <div class="cap">full agentic plan on Amazon Bedrock <em>(Milestone 2: {asu_sec:.0f} s)</em></div></div>
</div>

<div class="grid">
  <div class="panel">
    <h2><span class="n" style="background:{CRITICAL}">1</span>The challenge</h2>
    <p class="sub">Moving hundreds of interdependent servers to the cloud is still planned by hand. A plan must respect:</p>
    <div class="rowicon"><div class="ic" style="background:#e9f2fd">{icon('link', 36, P1)}</div>
      <p><b>Dependencies:</b> a caller never moves before the servers it calls</p></div>
    <div class="rowicon"><div class="ic" style="background:#fdefe7">{icon('box', 36, B1)}</div>
      <p><b>Capacity:</b> ≤ 3,000 GB transferred per wave</p></div>
    <div class="rowicon"><div class="ic" style="background:#e6f7f0">{icon('flag', 36, "#13865d")}</div>
      <p><b>Business asks:</b> “move CRM early”, “start with a pilot”</p></div>
    <div class="rowicon"><div class="ic" style="background:#efedfc">{icon('shield', 36, "#6250d6")}</div>
      <p><b>Risk &amp; cost:</b> old OS, PCI data, right-sized AWS instances</p></div>
  </div>
  <div class="panel">
    <h2><span class="n" style="background:#6250d6">2</span>Design rule</h2>
    <p style="font-size:29px;font-weight:600;line-height:1.25">The LLM <span style="color:{P1}">decides &amp; explains</span>;
      code <span style="color:{TOOL_C}">computes &amp; checks</span>.</p>
    <div class="duo">
      <div class="box" style="background:{LLM_F}"><h3 style="color:{LLM_C}">{icon('bot', 32, LLM_C)}LLM agents</h3>
        <ul><li>interpret intent</li><li>pick bounded actions</li><li>draft review options</li><li>explain decisions</li></ul></div>
      <div class="box" style="background:{TOOL_F}"><h3 style="color:{TOOL_C}">{icon('gear', 32, TOOL_C)}Tools</h3>
        <ul><li>graph algorithms</li><li>sizing &amp; pricing</li><li>risk scores · waves</li><li>validation gate</li></ul></div>
    </div>
    <p class="sub" style="margin-top:12px">Every LLM output is schema-checked or fact-checked against tool output before it can touch the plan.</p>
  </div>
  <div class="panel">
    <h2><span class="n" style="background:{B0}">!</span>Why not just ask an LLM?</h2>
    <p class="sub">The stakeholder’s LLM-driven prototype (<b>B0</b>), run unmodified on our 4 benchmarks:</p>
    <div class="rowicon"><div class="ic" style="background:#fff1f1">{icon('cloud', 36, CRITICAL)}</div><p>picked <b>Azure, not AWS</b>, on 3 of 4</p></div>
    <div class="rowicon"><div class="ic" style="background:#fff1f1">{icon('flag', 36, CRITICAL)}</div><p>honored <b>0%</b> of early requests</p></div>
    <div class="rowicon"><div class="ic" style="background:#fff1f1">{icon('warn', 36, CRITICAL)}</div><p>left waves over 3 TB <b>unreported</b></p></div>
    <div class="callout"><b>Our fix:</b> agents act only through guarded tools, behind a validation gate, with a human in the loop.</div>
  </div>

  <div class="panel span3">
    <h2><span class="n" style="background:{P1}">3</span>How it works
      <span style="font:400 25px 'Segoe UI Variable Text';color:#4a4f63;margin-left:6px">a LangGraph supervisor routes every step</span>
      <span class="legend h2legend">
      <span><i class="ring" style="border-color:{v1.HUM_C};background:{v1.HUM_F}"></i>Human decision</span>
      <span><i class="ring" style="border-color:{LLM_C};background:{LLM_F}"></i>LLM agent (+ “Ask the plan” Q&amp;A)</span>
      <span><i class="ring" style="border-color:{TOOL_C};background:{TOOL_F}"></i>Deterministic tool</span></span></h2>
    {v1.swimlane()}
  </div>

  <div class="panel">
    <h2><span class="n" style="background:{GOOD}">4</span>Hard requirements met</h2>
    <p class="sub" style="font-size:23px">0 dependency violations · no unreported wave &gt; 3 TB · no undersized or non-AWS server · early requests on time</p>
    <table class="score"><tr><th>System</th><th>D1</th><th>D2</th><th>D3·30</th><th>D3·100</th></tr>
      {score_row('P1', 'P1 (ours)', P1)}{score_row('B1', 'B1 greedy', B1)}{score_row('B0', 'B0 stakeholder', B0)}</table>
    <p class="sub" style="margin-top:6px">Repair Agent fixed all <b>{undersized_fixed}</b> undersized servers that B1 left.</p>
  </div>
  <div class="panel">
    <h2><span class="n" style="background:{P1}">5</span>Early requests on time</h2>
    <div class="legend"><span><i style="background:{P1}"></i>P1 (ours)</span><span><i style="background:{B1}"></i>B1 greedy</span>
      <span><i style="background:{B0}"></i>B0 stakeholder</span></div>
    {v1.chart_early(S)}
  </div>
  <div class="panel">
    <h2><span class="n" style="background:#6250d6">6</span>Agent accuracy</h2>
    <div class="legend"><span><i style="background:{P1}"></i>P1 agents</span><span><i style="background:{B0}"></i>B0-style GraphCypherQAChain</span></div>
    {v1.chart_agents(qa, ce)}
  </div>

  <div class="panel span2">
    <h2><span class="n" style="background:{B1}">7</span>The web app: anyone can plan a migration
      <span style="font:400 23px 'Segoe UI Variable Text';color:#4a4f63;margin-left:6px">real screens from the live deployment</span></h2>
    <div class="screens">
      {browser_frame(img("screen_plan.png"), host, 812)}
      <div class="phone"><img src="{img("screen_mobile.png")}" alt=""></div>
      <div class="caps">
        <div class="fcap"><div class="ic" style="background:#fdefe7">{icon('chat', 28, B1)}</div><p><b>Chat</b><br>constraints in plain English</p></div>
        <div class="fcap"><div class="ic" style="background:#e9f2fd">{icon('user', 28, P1)}</div><p><b>Review</b><br>agents draft, you decide</p></div>
        <div class="fcap"><div class="ic" style="background:#e6f7f0">{icon('link', 28, "#13865d")}</div><p><b>Explore</b><br>waves, costs, dependency map</p></div>
        <div class="fcap"><div class="ic" style="background:#efedfc">{icon('trace', 28, "#6250d6")}</div><p><b>Ask &amp; audit</b><br>Q&amp;A, every AI call traced</p></div>
        <div class="fcap"><div class="ic" style="background:#fff1f1">{icon('test', 28, CRITICAL)}</div><p><b>65 tests</b><br>unit · API · browser E2E</p></div>
      </div>
    </div>
  </div>
  <div class="panel">
    <h2><span class="n" style="background:#01a88d">8</span>Live on AWS</h2>
    {aws_diagram()}
    <table class="bench"><tr><th>Same D1 plan</th><th>time</th><th>LLM calls</th><th>tokens</th><th>fallbacks</th><th>valid</th></tr>
      {bench}</table>
  </div>

  <div class="panel span3 footer2">
    <div class="qr">{v1.qr_svg(share, 132)}</div>
    <div><h3>Scan to try it live</h3><p>{esc(url)}</p>{f'<span class="code">access code: {esc(code)}</span>' if code else ''}</div>
    <div class="qr">{v1.qr_svg(v1.REPO_URL, 132)}</div>
    <div><h3>Code &amp; data</h3><p>github.com/Pegasus1106/ cloud-migration-ai-agent-pipeline</p></div>
    <div class="lim"><h3>Limits &amp; next steps</h3><ul><li>compute-only list prices; savings illustrative</li>
      <li>next: transfer-time model, multi-region pricing</li></ul></div>
  </div>
</div>
"""
    css = v1.CSS.replace("grid-template-rows: 522px 600px 522px 594px 168px; gap: 28px 36px;",
                         "grid-template-rows: 512px 586px 508px 636px 164px; gap: 26px 36px;")
    css = css.replace(".grid { position: absolute; left: 64px; right: 64px; top: 880px;",
                      ".grid { position: absolute; left: 64px; right: 64px; top: 876px;")
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Agentic Cloud Migration Planner · Group 02</title>'
            f'<style>{css}{CSS2}</style></head><body>{body}</body></html>')


def render() -> None:
    OUT_HTML.write_text(build(), encoding="utf-8")
    OUT_PDF.unlink(missing_ok=True)
    subprocess.run([v1.browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--run-all-compositor-stages-before-draw", "--virtual-time-budget=6000",
                    f"--print-to-pdf={OUT_PDF}", OUT_HTML.as_uri()], check=True, capture_output=True, timeout=240)
    from pypdf import PdfReader
    reader = PdfReader(str(OUT_PDF))
    box = reader.pages[0].mediabox
    print(f"PDF: {OUT_PDF}  pages={len(reader.pages)}  size={float(box.width) / 72:.2f} x {float(box.height) / 72:.2f} in")
    import pypdfium2 as pdfium
    im = pdfium.PdfDocument(str(OUT_PDF))[0].render(scale=1.0).to_pil()
    im.save(OUT_PNG)
    print(f"Preview: {OUT_PNG} {im.size}")


if __name__ == "__main__":
    render()
