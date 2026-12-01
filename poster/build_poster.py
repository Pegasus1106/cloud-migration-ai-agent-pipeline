"""Poster v3: ASU-styled academic poster, 24 x 36 in portrait, print-ready vector PDF.

    venv\\Scripts\\python.exe poster\\build_poster.py           # -> poster/Group02_Poster.pdf + poster/preview.png
    venv\\Scripts\\python.exe poster\\build_poster.py --check   # also report how full each section is (overflow check)

Design follows the ASU brand (maroon #8C1D40, gold #FFC627; black, white, gray and beige as secondaries; Arial)
and the Fulton Schools FURI poster guide (title on a full-width color block, three columns, white background,
no all caps, references along the bottom). Everything is HTML + inline SVG printed to PDF by headless Edge/Chrome
at the final size, so text, charts and diagrams stay vector.

Sources: results/ (Milestone 2 evaluation), runs/bedrock-* (Bedrock runs), deploy/.deploy-state.json (live URL),
results/screenshots/live/ (one real session on the deployed app, quoted in the worked example).

Optional: an official ASU logo (white version, PNG from the ASU Brand Library, only if your course or event allows
students to use it) saved as poster/assets/asu_logo_white.png is placed at the left of the title block.
The previous posters are kept in poster/v1/ (Milestone) and poster/v2/.
"""

import argparse
import base64
import html
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASSETS = HERE / "assets"
SHOTS = ROOT / "results" / "screenshots" / "live"
OUT_HTML, OUT_PDF, OUT_PNG = HERE / "poster.html", HERE / "Group02_Poster.pdf", HERE / "preview.png"
REPO_URL = "https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline"

# ---- ASU brand palette (brandguide.asu.edu/brand-elements/design/color) -------------------------------------
MAROON, GOLD = "#8C1D40", "#FFC627"
INK, INK2, MUTED = "#191919", "#484848", "#747474"      # text: primary / secondary / muted (ASU grays)
GRID = "#E3E3E3"
# Chart series. Emphasis design: our system in maroon, the two baselines in gold and gray.
# dataviz validate_palette.py on white (--pairs all): CVD worst dE 12.6 (target 8), normal-vision 19.7 (floor 15),
# both PASS. Gold is under 3:1 against white, so every bar carries a direct value label (the required relief).
C_OURS, C_GREEDY, C_B0 = MAROON, GOLD, MUTED

esc = html.escape
_FONTS: dict = {}


def tw(text: str, size: int, bold: bool = False) -> float:
    """Rendered width of `text` in Arial at `size` px (layout of SVG labels)."""
    key = (size, bold)
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)
    return _FONTS[key].getlength(text)


# ================================================================================================= data
def _json(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def load() -> dict:
    res = ROOT / "results"
    S = _json(res / "eval_summary.json")
    qa = _json(res / "qa_eval_qwen3-coder-30b-a3b-instruct.json")["summary"]
    ce = _json(res / "constraint_eval_qwen3-coder-30b-a3b-instruct.json")["summary"]
    dep = _json(ROOT / "deploy" / ".deploy-state.json") or {}
    runs = {}
    for key, run, fallback in [("lite", "bedrock-nova2lite-d1", 26.0), ("pro", "bedrock-novapro-d1", 43.1)]:
        L = _json(ROOT / "runs" / run / "run_log.json")
        runs[key] = L["duration_sec"] if L else fallback
    return {"S": S, "qa": qa, "ce": ce, "dep": dep, "runs": runs}


# ================================================================================================= svg helpers
def svg_open(w: int, h: int) -> str:
    return (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
            f'font-family="Arial, Helvetica, sans-serif">')


def marker(mid: str, color: str = INK, size: float = 7) -> str:
    return (f'<marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="{size}" markerHeight="{size}" '
            f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{color}"/></marker>')


def T(x, y, s, size=22, bold=False, fill=INK, anchor="start", italic=False) -> str:
    a = (' font-weight="700"' if bold else "") + (' font-style="italic"' if italic else "")
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}"{a} fill="{fill}" text-anchor="{anchor}">{esc(str(s))}</text>'


def line(x1, y1, x2, y2, color=INK, width=2.0, dash="", mid="") -> str:
    d = f' stroke-dasharray="{dash}"' if dash else ""
    m = f' marker-end="url(#{mid})"' if mid else ""
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}"{d}{m}/>'


def poly(points, color=INK, width=3.0, mid="") -> str:
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    m = f' marker-end="url(#{mid})"' if mid else ""
    return f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="miter"{m}/>'


def rect(x, y, w, h, fill) -> str:
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"/>'


def fmt_pct(v: float) -> str:
    return f"{v:.0f}" if abs(v - round(v)) < 0.05 else f"{v:.1f}"


# ================================================================================================= figure 1
def fig_waves() -> str:
    """Three waves from the real D1 plan (runs/bedrock-novapro-d1: plan.csv + wave_summary.json)."""
    W, H = 646, 420
    FS, BH, X0, LIM = 18, 42, 150, 300            # server font, box height, chain start, px per 3,000 GB
    s = [svg_open(W, H), "<defs>", marker("f1", INK2, 6.5), "</defs>"]

    def server(x, y, name, early):
        w = tw(name, FS) + 16
        s.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{BH}" fill="{GOLD if early else "#fff"}" '
                 f'stroke="{INK2}" stroke-width="2"/>')
        s.append(T(x + w / 2, y + BH / 2 + 6.5, name, FS, anchor="middle"))
        return w

    def chains(y, groups, early, cycle=False):
        x = X0
        for gi, g in enumerate(groups):
            if gi:
                x += 16
            for i, name in enumerate(g):
                if i:
                    gap = 40 if cycle else 26
                    if cycle:   # servers that call each other: one arrow each way
                        s.append(line(x + 3, y + BH / 2 - 7, x + gap - 3, y + BH / 2 - 7, INK2, 2.2, mid="f1"))
                        s.append(line(x + gap - 3, y + BH / 2 + 7, x + 3, y + BH / 2 + 7, INK2, 2.2, mid="f1"))
                    else:
                        s.append(line(x + 2, y + BH / 2, x + gap - 2, y + BH / 2, INK2, 2.2, mid="f1"))
                    x += gap
                x += server(x, y, name, name in early)

    def capacity(y, gb, label):
        bw = LIM * gb / 3000 if gb <= 3000 else 380
        s.append(rect(X0, y, bw, 20, MAROON))
        if gb > 3000:   # broken bar: far over the limit
            s.append(f'<path d="M{X0 + 330},{y - 3} l10,0 l-8,26 l-10,0 z" fill="#fff"/>')
        s.append(line(X0 + LIM, y - 9, X0 + LIM, y + 29, INK, 2.5, dash="6 4"))
        s.append(T(X0 + bw + 12, y + 17, label, 19, bold=gb > 3000))

    rows = [  # (top, wave, tag, tag color, server chains, early servers, cycle, GB, bar label)
        (2, "Wave 0", "pilot", INK2, [["hr-web-01", "hr-app-01", "hr-db-01"], ["qa-sim-01"]], set(), False,
         1000, "1,000 GB · 4 servers"),
        (128, "Wave 1", "early requests", INK2, [["pay-app-01", "pay-db-01"], ["crm-web-01", "crm-db-01"]],
         {"pay-app-01", "pay-db-01", "crm-web-01", "crm-db-01"}, False, 2970, "2,970 GB · 7 servers"),
        (284, "Wave 3", "exception", MAROON, [["dw-node-01", "dw-master-01", "dw-node-02"]], set(), True,
         45000, "45,000 GB"),
    ]
    for top, wave, tag, tag_c, groups, early, cyc, gb, lab in rows:
        s.append(T(0, top + 30, wave, 26, bold=True))
        s.append(T(0, top + 58, tag, 20, fill=tag_c, bold=tag_c == MAROON))
        chains(top + 6, groups, early, cyc)
        capacity(top + 70, gb, lab)
    s.append(T(X0, 262, "Wave 2: 9 servers, 3,000 GB (not shown)", 19, fill=MUTED, italic=True))
    s.append(T(X0 + LIM, 412, "3,000 GB limit", 19, anchor="middle", fill=INK2))
    s.append("</svg>")
    return "".join(s)


# ================================================================================================= figure 2
FLOW_W, NW, NH, NG = 2136, 237, 104, 34
FLOW_XS = [i * (NW + NG) for i in range(8)]


def workflow() -> str:
    """Main chain left to right, with the gate's two side loops (repair; person) and the Q&A branch."""
    top = 28                       # room for the "passed" label
    yb = top + NH + 64             # branch row
    ymid = top + NH + 30           # horizontal routing under the main row
    ylow = yb + NH + 26            # routing under the branch row
    xs = FLOW_XS
    main = [
        ("person", "State the goal", "in plain English"),
        ("llm", "Constraint Agent", "turns the chat into settings"),
        ("person", "Confirm settings", "nothing runs before this"),
        ("code", "Build the plan", "graph, sizes, prices, risk, waves"),
        ("gate", "Validation gate", "checks every rule"),
        ("llm", "Explainers", "say why, fact-checked"),
        ("code", "Export", "plan, costs, audit trail"),
        ("person", "Approve", "then ask it questions"),
    ]
    branch = [
        (3, "llm", "Repair Agent", "resizes undersized servers"),
        (5, "llm", "Review drafter", "writes up each open item"),
        (6, "person", "You decide", "approve, exclude or reject"),
        (7, "llm", "Ask the plan", "read-only database queries"),
    ]
    for _, t, sub in main + [b[1:] for b in branch]:       # every node must fit: one title line, two sub lines
        assert tw(t, 25, True) <= NW - 34 and tw(sub, 21) <= 2 * (NW - 40), (t, sub)
    nodes = [(xs[i], top, k, t, sub) for i, (k, t, sub) in enumerate(main)]
    nodes += [(xs[i], yb, k, t, sub) for i, k, t, sub in branch]
    html_nodes = "".join(
        f'<div class="n {k}" style="left:{x}px;top:{y}px;width:{NW}px;height:{NH}px"><b>{esc(t)}</b>'
        f'<span>{esc(sub)}</span></div>' for x, y, k, t, sub in nodes)

    H = ylow + 34
    s = [svg_open(FLOW_W, H), "<defs>", marker("wf", INK, 6), "</defs>"]
    cy, bot = top + NH / 2, top + NH
    for i in range(7):                                       # main chain
        s.append(line(xs[i] + NW + 2, cy, xs[i + 1] - 3, cy, INK, 3, mid="wf"))
    s.append(T(xs[4] + NW + NG / 2, top - 9, "passed", 20, anchor="middle", italic=True, fill=INK2))
    # gate -> Repair Agent ("fixable"); Repair Agent -> Build the plan ("re-price"); the gate then checks again
    s.append(poly([(xs[4] + 44, bot), (xs[4] + 44, ymid), (xs[3] + NW - 44, ymid), (xs[3] + NW - 44, yb - 3)],
                  mid="wf"))
    s.append(T(xs[3] + NW - 32, ymid + 25, "fixable", 20, italic=True, fill=INK2))
    s.append(line(xs[3] + 60, yb, xs[3] + 60, bot + 3, INK, 3, mid="wf"))
    s.append(T(xs[3] + 50, ymid + 25, "re-price", 20, anchor="end", italic=True, fill=INK2))
    # gate -> Review drafter ("needs a person") -> Decide -> back to the gate ("decisions, checked again")
    s.append(poly([(xs[4] + NW - 44, bot), (xs[4] + NW - 44, ymid), (xs[5] + 44, ymid), (xs[5] + 44, yb - 3)],
                  mid="wf"))
    s.append(T(xs[5] + 56, ymid + 25, "needs a person", 20, italic=True, fill=INK2))
    s.append(line(xs[5] + NW + 2, yb + NH / 2, xs[6] - 3, yb + NH / 2, INK, 3, mid="wf"))
    s.append(poly([(xs[6] + NW / 2, yb + NH), (xs[6] + NW / 2, ylow), (xs[4] + NW / 2, ylow),
                   (xs[4] + NW / 2, bot + 3)], mid="wf"))
    s.append(T(xs[5] + NW / 2, ylow + 25, "decisions, checked again", 20, anchor="middle", italic=True, fill=INK2))
    # Approve the plan -> Ask the plan
    s.append(line(xs[7] + NW / 2, bot + 2, xs[7] + NW / 2, yb - 3, INK, 3, mid="wf"))
    s.append(T(xs[7] + NW / 2 + 10, ymid + 25, "questions", 20, italic=True, fill=INK2))
    s.append("</svg>")
    return f'<div class="flow" style="height:{H}px">{"".join(s)}{html_nodes}</div>'


# ================================================================================================= charts
def chart_early(S: dict) -> str:
    """Grouped columns: early-migration requests placed on time, per dataset and system (legend on top)."""
    W, H = 646, 268
    L, R, TOP, B = 62, 6, 64, 58
    pw, ph = W - L - R, H - TOP - B
    ds = [("D1", "D1", "50 servers"), ("D2", "D2", "83 servers"), ("D3_30", "D3-30", "30 servers"),
          ("D3_100", "D3-100", "100 servers")]
    series = [("P1", "Ours (P1)", C_OURS), ("B1", "Greedy (B1)", C_GREEDY), ("B0", "Stakeholder (B0)", C_B0)]
    s = [svg_open(W, H)]
    x = 0
    for _, name, col in series:                             # legend
        s.append(rect(x, 2, 20, 20, col))
        s.append(T(x + 28, 19, name, 20, fill=INK2))
        x += 28 + tw(name, 20) + 30
    for t in (0, 25, 50, 75, 100):
        y = TOP + ph * (1 - t / 100)
        s.append(line(L, y, W - R, y, GRID if t else INK, 1.5 if t else 2))
        s.append(T(L - 10, y + 7, f"{t}%", 19, anchor="end", fill=INK2))
    gw, bw, gap = pw / 4, 38, 5
    for gi, (key, name, sub) in enumerate(ds):
        cx = L + gw * (gi + 0.5)
        x0 = cx - (3 * bw + 2 * gap) / 2
        for si, (sys_, _, col) in enumerate(series):
            v = float(S[f"{key}|{sys_}"]["early_satisfied_pct"] or 0)
            h = ph * v / 100
            xb, yb = x0 + si * (bw + gap), TOP + ph - h
            if h > 0:
                s.append(rect(xb, yb, bw, h, col))
            s.append(T(xb + bw / 2, yb - 8, fmt_pct(v), 19, anchor="middle", bold=sys_ == "P1"))
        s.append(T(cx, TOP + ph + 27, name, 21, bold=True, anchor="middle"))
        s.append(T(cx, TOP + ph + 50, sub, 18, anchor="middle", fill=MUTED))
    s.append("</svg>")
    return "".join(s)


def chart_agents(qa: dict, ce: dict) -> str:
    """Horizontal bars: Constraint Agent accuracy vs the Milestone 1 target, and Ask-the-plan vs B0's chain."""
    W, H = 646, 452
    BX, BW, RS = 262, 300, 46         # bar x, bar width for 100%, row step
    s = [svg_open(W, H)]
    s.append(T(0, 26, f"Constraint Agent: {ce['cases']} chat requests", 23, bold=True))
    rows = [("All requests", ce["overall_accuracy_pct"]),
            (f"Clear ({ce['clear']}): exact settings", ce["clear_exact_match_pct"]),
            (f"Ambiguous ({ce['ambiguous']}): asked first", ce["ambiguous_clarified_pct"])]
    y0 = 50
    for i, (lab, v) in enumerate(rows):
        y = y0 + i * RS
        s.append(T(0, y + 20, lab, 20, fill=INK2))
        s.append(rect(BX, y, BW * v / 100, 26, C_OURS))
        s.append(T(BX + BW * v / 100 + 8, y + 20, f"{fmt_pct(v)}%", 20, bold=True))
    tx = BX + BW * ce["milestone1_target_pct"] / 100
    s.append(line(tx, y0 - 8, tx, y0 + 3 * RS - 10, INK, 2.5, dash="7 5"))
    s.append(T(tx, y0 + 3 * RS + 12, f"Milestone 1 target {ce['milestone1_target_pct']:.0f}%", 19, anchor="middle",
               fill=INK2))

    y1 = 256
    s.append(T(0, y1, f"Ask the plan: {qa['P1']['questions']} questions", 23, bold=True))
    s.append(rect(0, y1 + 16, 20, 20, C_OURS))
    s.append(T(28, y1 + 33, "Ours", 20, fill=INK2))
    s.append(rect(96, y1 + 16, 20, 20, C_B0))
    s.append(T(124, y1 + 33, "LangChain GraphCypherQAChain (as in B0)", 20, fill=INK2))
    for gi, (lab, k) in enumerate([("Correct rows", "rows_correct_pct"), ("Correct answers", "answer_correct_pct")]):
        y = y1 + 60 + gi * 70
        s.append(T(0, y + 33, lab, 20, fill=INK2))
        for si, (sysk, col) in enumerate([("P1", C_OURS), ("B0-style", C_B0)]):
            v, yy = qa[sysk][k], y + si * 28
            s.append(rect(BX, yy, BW * v / 100, 24, col))
            s.append(T(BX + BW * v / 100 + 8, yy + 19, f"{fmt_pct(v)}%", 19, bold=si == 0))
    s.append("</svg>")
    return "".join(s)


def chart_speed(runs: dict, S: dict) -> str:
    """Horizontal bars: wall time of one full agentic plan on D1 (50 servers) per model. All bars are our system."""
    BX, BW, MAXS, RH = 262, 300, 160.0, 52
    W, H = 646, 3 * RH + 34
    rows = [("Nova 2 Lite", "Amazon Bedrock", runs["lite"], False),
            ("Nova Pro", "Amazon Bedrock, deployed", runs["pro"], True),
            ("qwen3-coder-30B", "ASU Voyager (Milestone 2)", S["D1|P1"]["latency_sec"], False)]
    s = [svg_open(W, H)]
    for t in (0, 50, 100, 150):
        x = BX + BW * t / MAXS
        s.append(line(x, 4, x, 3 * RH + 4, GRID if t else INK, 1.5 if t else 2))
        s.append(T(x, 3 * RH + 26, f"{t} s", 19, anchor="middle", fill=INK2))
    for i, (model, where, sec, deployed) in enumerate(rows):
        y = 6 + i * RH
        s.append(T(0, y + 18, model, 21, bold=True))
        s.append(T(0, y + 41, where, 18, fill=MUTED))
        s.append(rect(BX, y + 6, BW * sec / MAXS, 28, C_OURS))
        s.append(T(BX + BW * sec / MAXS + 8, y + 27, f"{sec:.0f} s", 20, bold=deployed))
    s.append("</svg>")
    return "".join(s)


def deploy_diagram() -> str:
    W, BH, GAP = 646, 44, 16
    rows = [("Visitor", "phone or laptop, through the QR code"),
            ("Amazon CloudFront", "HTTPS and security headers"),
            ("Amazon EC2 (Docker)", "FastAPI app (6 agents) + Neo4j"),
            ("Amazon Bedrock", "Nova Pro, called through an IAM role")]
    H = len(rows) * BH + (len(rows) - 1) * GAP
    s = [svg_open(W, H), "<defs>", marker("dp", INK, 6), "</defs>"]
    for i, (title, sub) in enumerate(rows):
        y = i * (BH + GAP)
        s.append(f'<rect x="1" y="{y + 1}" width="{W - 2}" height="{BH - 2}" fill="#fff" stroke="{MUTED}" stroke-width="2"/>')
        s.append(rect(1, y + 1, 10, BH - 2, MAROON if i == 2 else MUTED))
        s.append(T(26, y + 30, title, 22, bold=True))
        s.append(T(26 + tw(title, 22, True) + 14, y + 30, sub, 20, fill=INK2))
        if i:
            s.append(line(W / 2, y - GAP + 1, W / 2, y - 2, INK, 2.5, mid="dp"))
    s.append("</svg>")
    return "".join(s)


# ================================================================================================= misc assets
def qr_svg(url: str, size: int) -> str:
    import qrcode
    import qrcode.image.svg
    svg = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=0).to_string(encoding="unicode")
    svg = svg[svg.find("<svg"):]
    return svg.replace("<svg ", f'<svg width="{size}" height="{size}" ', 1)


def png_data(path: Path, max_w: int) -> str:
    im = Image.open(path).convert("RGB")
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def results_table(S: dict) -> str:
    ds = ["D1", "D2", "D3_30", "D3_100"]

    def total(sys_, *keys):
        return sum(int(S[f"{d}|{sys_}"].get(k) or 0) for d in ds for k in keys)

    def passed(sys_):
        return sum(bool(S[f"{d}|{sys_}"]["valid_plan"]) for d in ds)

    cols = [("P1", "Ours", C_OURS), ("B1", "Greedy", C_GREEDY), ("B0", "Stakeholder", C_B0)]
    head = "".join(f'<th><i class="sw" style="background:{c}"></i>{k}<br>{n}</th>' for k, n, c in cols)
    rows = [("Dependency violations", lambda k: total(k, "dependency_violations")),
            ("Unreported waves &gt; 3 TB", lambda k: total(k, "over_limit_unreported")),
            ("Undersized or non-AWS", lambda k: total(k, "undersized", "unsupported_sku"))]
    body = "".join(f"<tr><td>{lab}</td>" + "".join(f"<td>{fn(k)}</td>" for k, _, _ in cols) + "</tr>"
                   for lab, fn in rows)
    body += ('<tr class="total"><td>Datasets passing all rules</td>'
             + "".join(f"<td>{passed(k)} of 4</td>" for k, _, _ in cols) + "</tr>")
    return (f'<table class="res"><colgroup><col style="width:296px"><col><col><col></colgroup>'
            f'<thead><tr><th></th>{head}</tr></thead><tbody>{body}</tbody></table>')


# ================================================================================================= page
CSS = """
@page { size: 24in 36in; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; width: 2304px; height: 3456px; }
body { position: relative; overflow: hidden; background: #fff; color: #191919;
  font-family: Arial, Helvetica, sans-serif; font-size: 29px; line-height: 1.32;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
p { margin: 0 0 14px; }
.hl { color: #8C1D40; font-weight: 700; }

/* title block: full-width maroon band and a gold rule */
.top { position: absolute; left: 0; top: 0; width: 2304px; height: 318px; background: #8C1D40; color: #fff; }
.top .logo { position: absolute; left: 72px; top: 66px; height: 184px; }
.top .tb { position: absolute; left: 72px; top: 40px; right: 560px; }
.top h1 { margin: 0; font-size: 96px; line-height: 1; font-weight: 700; letter-spacing: -0.5px; }
.top .sub { margin: 18px 0 0; font-size: 36px; line-height: 1.2; }
.top .authors { margin: 22px 0 0; font-size: 34px; font-weight: 700; }
.top .aff { margin: 6px 0 0; font-size: 28px; color: #FFC627; }
.top .qrs { position: absolute; right: 64px; top: 30px; display: flex; gap: 24px; }
.top .qr .box { background: #fff; padding: 10px; width: 208px; height: 208px; }
.top .qr .box svg { display: block; }
.top .qr p { margin: 8px 0 0; font-size: 23px; font-weight: 700; text-align: center; }
.rule { position: absolute; left: 0; top: 318px; width: 2304px; height: 14px; background: #FFC627; }

/* sections: square boxes with a maroon heading bar */
.grid { position: absolute; left: 56px; top: 360px; width: 2192px; height: 3000px; display: grid;
  grid-template-columns: repeat(3, 1fr); grid-template-rows: 750px 928px 756px 1fr; gap: 32px 44px; }
.sec { border: 2px solid #C8C8C8; display: flex; flex-direction: column; min-height: 0; background: #fff; }
.sec > h2 { margin: 0; flex: none; background: #8C1D40; color: #fff; font-size: 42px; line-height: 1.15;
  font-weight: 700; padding: 11px 24px 10px; }
.sec > h2 .aside { float: right; font-size: 27px; font-weight: 400; color: #FFC627; padding-top: 10px; }
.sec > .body { flex: 1; min-height: 0; overflow: hidden; padding: 18px 24px 14px; }
.span2 { grid-column: span 2; } .span3 { grid-column: 1 / -1; }

ol.rules { list-style: none; margin: 4px 0 14px; padding: 0; counter-reset: r; }
ol.rules li { position: relative; padding-left: 58px; margin: 0 0 12px; counter-increment: r; }
ol.rules li::before { content: counter(r); position: absolute; left: 0; top: -1px; width: 40px; height: 40px;
  background: #FFC627; color: #191919; font-weight: 700; font-size: 26px; line-height: 40px; text-align: center; }
ul.dots { margin: 0 0 14px; padding-left: 34px; } ul.dots li { margin: 0 0 6px; }
.callout { background: #FFF2C7; border-left: 12px solid #FFC627; padding: 12px 18px; }
.callout p { margin: 0; }
.cap { font-size: 23px; line-height: 1.3; color: #484848; margin: 10px 0 0; }
.cap b { color: #191919; }
.small { font-size: 25px; line-height: 1.3; }
.legend { display: flex; flex-wrap: wrap; gap: 6px 26px; font-size: 22px; color: #484848; }
.legend i { display: inline-block; width: 22px; height: 22px; vertical-align: -4px; margin-right: 8px; }
.legend i.person { background: #FFF2C7; border: 3px solid #E0A800; }
.legend i.llm { background: #F5E6EB; border: 3px solid #8C1D40; }
.legend i.code { background: #EFEFEF; border: 3px solid #747474; }
.legend i.gate { background: #191919; }

/* figure 2: workflow and the worked example */
.lead { display: flex; justify-content: space-between; align-items: center; gap: 30px; }
.lead p { margin: 0; }
.flow { position: relative; width: 2136px; margin: 6px 0 0; }
.flow svg { position: absolute; left: 0; top: 0; }
.flow .n { position: absolute; padding: 8px 14px; border: 3px solid; display: flex; flex-direction: column;
  justify-content: center; }
.flow .n b { font-size: 25px; line-height: 1.15; }
.flow .n span { font-size: 21px; line-height: 1.2; color: #484848; margin-top: 3px; }
.flow .person { background: #FFF2C7; border-color: #E0A800; }
.flow .llm { background: #F5E6EB; border-color: #8C1D40; }
.flow .code { background: #EFEFEF; border-color: #747474; }
.flow .gate { background: #191919; border-color: #191919; color: #fff; }
.flow .gate span { color: #E3E3E3; }
.ex-title { font-size: 27px; font-weight: 700; margin: 6px 0 10px; }
.ex-title span { font-weight: 400; color: #484848; }
.ex { display: grid; grid-template-columns: repeat(4, 1fr); gap: 22px; }
.ex > div { background: #F7F3EA; border-top: 6px solid #8C1D40; padding: 10px 16px 4px; font-size: 22.5px;
  line-height: 1.3; }
.ex h3 { margin: 0 0 6px; font-size: 25px; }
.ex p { margin: 0 0 8px; }
.ex .q { font-style: italic; }
.ex .who { font-style: normal; font-weight: 700; }

/* results */
table.res { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 23px; border-top: 2px solid #191919; }
table.res th { font-size: 19px; font-weight: 700; text-align: center; padding: 6px 2px; vertical-align: bottom;
  line-height: 1.2; border-bottom: 2px solid #191919; }
table.res th:first-child, table.res td:first-child { text-align: left; }
table.res td { padding: 6px 2px; border-bottom: 1px solid #D0D0D0; text-align: center; }
table.res tr.total td { font-weight: 700; border-bottom: 2px solid #191919; }
table.res .sw { display: inline-block; width: 15px; height: 15px; margin-right: 6px; vertical-align: -1px; }

/* screenshots */
.shots { display: flex; gap: 26px; justify-content: center; align-items: flex-end; }
.shot img { display: block; border: 2px solid #C8C8C8; }
.shot .cap { margin-top: 6px; }

.foot { position: absolute; left: 56px; right: 56px; top: 3374px; height: 70px; border-top: 4px solid #8C1D40;
  padding-top: 8px; display: grid; grid-template-columns: 1.75fr 1fr; gap: 40px; font-size: 20px;
  line-height: 1.3; color: #484848; }
.foot p { margin: 0; }
.foot b { color: #191919; }
"""

CHECK_JS = """<script>
window.addEventListener('load', () => {
  const out = [...document.querySelectorAll('.sec')].map(s => {
    const b = s.querySelector('.body'), top = b.getBoundingClientRect().top;
    const pad = parseFloat(getComputedStyle(b).paddingBottom);
    const used = Math.max(...[...b.children].map(c => c.getBoundingClientRect().bottom - top)) + pad;
    return {sec: s.querySelector('h2').firstChild.textContent.trim(), free: Math.round(b.clientHeight - used)};
  });
  document.title = JSON.stringify(out);
});
</script>"""


def build(check: bool = False) -> str:
    D = load()
    S, qa, ce, dep, runs = D["S"], D["qa"], D["ce"], D["dep"], D["runs"]
    url = dep.get("url", "https://<cloudfront-domain>")
    share, code = dep.get("share_link", url), dep.get("access_code", "")
    host = url.replace("https://", "")
    logo_p = ASSETS / "asu_logo_white.png"
    logo = f'<img class="logo" src="{png_data(logo_p, 1200)}" alt="Arizona State University">' if logo_p.exists() else ""
    tb_style = ' style="left:430px"' if logo else ""

    shots = [(SHOTS / "02_constraints.png", 1500, 462, "(a) Chat with the Constraint Agent"),
             (SHOTS / "05_plan.png", 1500, 462, "(b) The finished plan: waves, cost, risk"),
             (ASSETS / "screen_mobile.png", 560, 145, "(c) On a phone")]
    shots_html = "".join(
        f'<div class="shot"><img src="{png_data(p, mw)}" style="width:{w}px" alt="">'
        f'<p class="cap">{esc(c)}</p></div>' for p, mw, w, c in shots if p.exists())

    body = f"""
<div class="top">
  {logo}
  <div class="tb"{tb_style}>
    <h1>Agentic Cloud Migration Planner</h1>
    <p class="sub">Turning a server inventory and a plain-English request into a checked, explained AWS migration plan</p>
    <p class="authors">Chaitanya Muzumdar, Dhruvik Asmani, Tejas Uttare, Vraj Chaudhari</p>
    <p class="aff">CSE 598 Capstone Project, Group 2 · School of Computing and Augmented Intelligence, Arizona State University</p>
  </div>
  <div class="qrs">
    <div class="qr"><div class="box">{qr_svg(share, 188)}</div><p>Try it live</p></div>
    <div class="qr"><div class="box">{qr_svg(REPO_URL, 188)}</div><p>Code and data</p></div>
  </div>
</div>
<div class="rule"></div>

<div class="grid">
  <section class="sec"><h2>The problem</h2><div class="body">
    <p>Companies move servers to the cloud in <b>waves</b>: groups of servers that are copied and switched over
      together. A wave plan must satisfy four rules:</p>
    <ol class="rules">
      <li><b>Dependency order.</b> A server never moves after a server it calls. The same wave is best.</li>
      <li><b>Capacity.</b> At most 3,000 GB of data is transferred per wave.</li>
      <li><b>Business requests</b>, such as “move the CRM app early” or “start with a small pilot wave”.</li>
      <li><b>Right size, known risk.</b> Each server gets an AWS instance big enough for it; risky ones (old
        operating system, payment data) are flagged.</li>
    </ol>
    <p>Checking this by hand gets hard fast: one of our test sets has 100 servers and 164 dependencies.</p>
  </div></section>

  <section class="sec"><h2>What a wave plan looks like</h2><div class="body">
    {fig_waves()}
    <p class="cap"><b>Figure 1.</b> Three waves of a real plan for our 50-server sample. Arrows point from a server
      to a server it calls; gold servers were requested early. The data-warehouse servers call each other, so they
      must move together. At 45,000 GB they exceed the limit, so a person approves them as an exception.</p>
  </div></section>

  <section class="sec"><h2>Why not just ask an LLM?</h2><div class="body">
    <p>The stakeholder’s prototype (<b>B0</b>) lets an LLM make the planning decisions. On our test sets it:</p>
    <ul class="dots">
      <li>picked <span class="hl">Azure instead of AWS</span> on 3 of 4</li>
      <li>put <span class="hl">0%</span> of early requests on time</li>
      <li>left <span class="hl">8 waves over 3,000 GB</span> unreported</li>
    </ul>
    <p>Our first version failed the same way: asked to label risk, the LLM labeled 40 servers it could not see,
      and got 22 wrong. A Windows Server 2008 payment server came out as <b>Low</b> risk.</p>
    <div class="callout"><p><b>Our design rule.</b> The LLM reads the request, picks from a fixed set of actions and
      explains. Code builds the plan and checks every rule. A person decides what the rules cannot.</p></div>
  </div></section>

  <section class="sec span3"><h2>How it works</h2><div class="body">
    <div class="lead"><p>A LangGraph supervisor runs each step and routes every problem the gate finds.</p>
      <div class="legend" style="flex:none"><span><i class="person"></i>You (a person)</span>
        <span><i class="llm"></i>LLM agent</span><span><i class="code"></i>Code (deterministic)</span>
        <span><i class="gate"></i>Validation gate</span></div></div>
    {workflow()}
    <p class="ex-title">Figure 2. One real session on the live app <span>(Amazon Nova Pro, 50-server sample)</span></p>
    <div class="ex">
      <div><h3>1. Chat and confirm</h3>
        <p class="q"><span class="who">You:</span> “Keep each wave under 3 TB, move the CRM and payment gateway apps
          early, and start with a small low-risk pilot wave.”</p>
        <p class="q"><span class="who">Constraint Agent:</span> “… A pilot wave will be created with a maximum of
          5 servers and 1.5 TB. The CRM and Payment Gateway applications will be migrated early … Please confirm
          this configuration.”</p>
        <p>You check the proposed settings and confirm.</p></div>
      <div><h3>2. Build and check</h3>
        <p>Code reads 50 servers with 38 dependencies, 3 dependency cycles and 3 incomplete records, prices each
          server on AWS, scores risk, and packs 11 waves with a 4-server pilot.</p>
        <p>The gate finds <b>9 blocking problems</b>. The Repair Agent fixes 5 of them by resizing undersized
          servers.</p></div>
      <div><h3>3. You review</h3>
        <p>The Review drafter writes up the 7 open items with a suggested action each, for example:</p>
        <p class="q">“Indivisible group SCC:SRV-040 needs 45,000 GB in wave 3 (limit 3,000 GB)”</p>
        <p>You approve, exclude or reject each one. After your 7 decisions the gate finds <b>0 blocking
          problems</b>.</p></div>
      <div><h3>4. Explain and ask</h3>
        <p>The plan passes: 11 waves, every early request on time, an estimated $13,068 a month on AWS.</p>
        <p class="q"><span class="who">Wave Explainer:</span> “Wave 0 moves the HR_Portal and QA_Tools applications …
          as a pilot wave to prove the process with whole small, low-risk, isolated applications …”</p>
        <p class="q"><span class="who">You:</span> “Which servers depend on hr-db-01?” <span class="who">Q&amp;A
          agent:</span> “… SRV-001 (hr-web-01) and SRV-002 (hr-app-01).”</p></div>
    </div>
  </div></section>

  <section class="sec"><h2>Does it follow the rules?</h2><div class="body">
    {results_table(S)}
    <p class="cap"><b>Table 1.</b> Totals over 4 datasets (263 servers). B1: same tools, greedy, no agents.
      B0: the stakeholder’s LLM-driven prototype.</p>
    <div style="height:14px"></div>
    {chart_early(S)}
    <p class="cap"><b>Figure 3.</b> Early-migration requests placed on time.</p>
  </div></section>

  <section class="sec"><h2>How well do the agents work?</h2><div class="body">
    {chart_agents(qa, ce)}
    <p class="cap"><b>Figure 4.</b> Agent accuracy on labeled benchmarks. Our Q&amp;A agent’s queries never failed
      ({qa['P1']['query_error_rate_pct']:.0f}% against {qa['B0-style']['query_error_rate_pct']:.1f}% for the chain),
      and the guarded tools rejected none of the agents’ 257 tool calls.</p>
  </div></section>

  <section class="sec"><h2>Fast and cheap on AWS</h2><div class="body">
    {chart_speed(runs, S)}
    <p class="cap"><b>Figure 5.</b> Time for one full plan with agents on the 50-server sample (one run each).</p>
    <div style="height:16px"></div>
    {deploy_diagram()}
    <p class="cap">One-command deploy (CloudFormation), no AWS keys on the server. About $1 to $1.50 a day, plus
      about $0.03 of tokens per plan.</p>
  </div></section>

  <section class="sec span2"><h2>Try the live web app<span class="aside">{esc(host)} · access code {esc(code)}</span></h2>
    <div class="body"><div class="shots">{shots_html}</div></div></section>

  <section class="sec"><h2>What we learned</h2><div class="body small">
    <ul class="dots">
      <li><b>Let code do the math.</b> Replacing every LLM step with a rule gives the same waves; the agents add
        the chat, repairs, explanations and Q&amp;A.</li>
      <li><b>Check what the LLM says.</b> Fact-checkers stopped 31 explanations that did not match the plan.</li>
      <li><b>Bigger was not better.</b> A 235B model made the same plan as the 30B one, four times slower.</li>
    </ul>
    <p><b>Limits.</b> Current costs are synthetic and AWS prices are list prices, so savings are illustrative.
      <b>Next:</b> transfer time per wave, more regions, a blind review by our stakeholder.</p>
  </div></section>
</div>

<div class="foot">
  <p><b>References.</b> [1] A. S. Sekar, migration-planning-ai (baseline B0), github.com/ananthsekar007/migration-planning-ai.
    [2] LangGraph, LangChain. [3] Neo4j Graph Data Science library. [4] EC2 prices from instances.vantage.sh and OS
    support dates from endoflife.date (both read 2026-11-08).</p>
  <p><b>Acknowledgments.</b> We thank our stakeholder, Ananth Sundararajan Sekar, for the baseline system and
    feedback.</p>
</div>
"""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>Agentic Cloud Migration Planner · Group 02</title><style>{CSS}</style>'
            f'{CHECK_JS if check else ""}</head><body>{body}</body></html>')


# ================================================================================================= render
def browser() -> str:
    for p in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"]:
        if Path(p).exists():
            return p
    for name in ("msedge", "google-chrome", "chromium", "chrome"):
        if shutil.which(name):
            return shutil.which(name)
    sys.exit("Need Microsoft Edge or Chrome to print the PDF.")


def print_pdf(page: Path, pdf: Path, timeout: float = 180) -> None:
    """Print `page` to `pdf` with headless Edge/Chrome.

    Each call gets its own throwaway profile, so an Edge window that is already open cannot take over the job.
    On Windows the Edge launcher returns before the PDF is written, so wait until the file exists and stops growing.
    """
    pdf.unlink(missing_ok=True)
    profile = tempfile.mkdtemp(prefix="poster-edge-")
    subprocess.run([browser(), "--headless=new", "--disable-gpu", f"--user-data-dir={profile}",
                    "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw", "--virtual-time-budget=6000",
                    f"--print-to-pdf={pdf}", page.as_uri()], check=True, capture_output=True, timeout=timeout)
    deadline, last = time.time() + timeout, -1
    while time.time() < deadline:
        size = pdf.stat().st_size if pdf.exists() else -1
        if size > 0 and size == last:
            break
        last = size
        time.sleep(1.0)
    else:
        sys.exit(f"The browser did not finish writing {pdf}.")
    time.sleep(1.0)
    shutil.rmtree(profile, ignore_errors=True)


def check_fit() -> None:
    """Print each section's spare height (negative = text overflows and is cut off).

    The page measures itself and puts the report in document.title, which the browser copies into the PDF metadata.
    """
    page, pdf = HERE / "_check.html", HERE / "_check.pdf"
    page.write_text(build(check=True), encoding="utf-8")
    try:
        print_pdf(page, pdf)
        from pypdf import PdfReader
        title = (PdfReader(str(pdf)).metadata or {}).get("/Title", "")
    finally:
        page.unlink(missing_ok=True)
        pdf.unlink(missing_ok=True)
    try:
        report = json.loads(title)
    except ValueError:
        print(f"check: no report in the PDF title ({title[:60]!r})")
        return
    for r in report:
        flag = "  OVERFLOW" if r["free"] < 0 else ""
        print(f"  {r['sec'][:34]:<34} free {r['free']:>5} px{flag}")


def render() -> None:
    OUT_HTML.write_text(build(), encoding="utf-8")
    print_pdf(OUT_HTML, OUT_PDF)
    from pypdf import PdfReader
    reader = PdfReader(str(OUT_PDF))
    box = reader.pages[0].mediabox
    print(f"PDF: {OUT_PDF}  pages={len(reader.pages)}  size={float(box.width) / 72:.2f} x {float(box.height) / 72:.2f} in")
    import pypdfium2 as pdfium
    im = pdfium.PdfDocument(str(OUT_PDF))[0].render(scale=1.0).to_pil()
    im.save(OUT_PNG)
    print(f"Preview: {OUT_PNG} {im.size}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="report spare/overflowing height per section")
    a = ap.parse_args()
    if a.check:
        check_fit()
    render()
