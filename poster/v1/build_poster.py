"""Build the 24 x 36 in portrait poster (print-ready vector PDF) from the project's real results.

    venv\\Scripts\\python.exe poster\\build_poster.py            # -> poster/Group02_Poster.pdf + preview.png

Everything is HTML + inline SVG (illustrations, diagram, charts, QR code), printed to PDF by headless
Microsoft Edge / Chrome at the exact page size. Numbers come from results/ (Milestone 2 evaluation).
"""

import html
import json
import math
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT_HTML = HERE / "poster.html"
OUT_PDF = HERE / "Group02_Poster_v1.pdf"
OUT_PNG = HERE / "preview.png"
REPO_URL = "https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline"

# ---- palette (dataviz reference palette; first three categorical slots validated all-pairs, light) ----
P1, B1, B0 = "#2a78d6", "#eb6834", "#1baf7a"
GOOD, CRITICAL = "#0ca30c", "#d03b3b"
INK, INK2, INK3, GRID = "#121626", "#4a4f63", "#7b8094", "#e6e8ef"
LLM_C, LLM_F = "#2a78d6", "#e9f2fd"
TOOL_C, TOOL_F = "#5b6275", "#f1f2f6"
HUM_C, HUM_F = "#e0662f", "#fdefe7"

esc = html.escape


# ============================================================================ data
def load_results() -> dict:
    s = json.loads((ROOT / "results" / "eval_summary.json").read_text(encoding="utf-8"))
    qa = json.loads((ROOT / "results" / "qa_eval_qwen3-coder-30b-a3b-instruct.json").read_text(encoding="utf-8"))
    ce = json.loads((ROOT / "results" / "constraint_eval_qwen3-coder-30b-a3b-instruct.json").read_text(encoding="utf-8"))
    plan = pd.read_csv(ROOT / "results" / "plans" / "D1_P1.csv")
    plan = plan[plan["Wave_ID"].notna()]
    waves = plan.groupby("Wave_ID").agg(n=("Server_ID", "count"), gb=("Transfer_GB", "sum"),
                                        early=("Early_Related", "max")).reset_index()
    return {"summary": s, "qa": qa["summary"], "ce": ce["summary"], "waves": waves}


# ============================================================================ small svg helpers
def icon(name: str, size: int = 44, color: str = "#fff") -> str:
    """Hand-drawn line icons (24-unit grid)."""
    paths = {
        "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
        "box": '<path d="M3 7l9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7"/><path d="M12 11v10"/>',
        "flag": '<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>',
        "shield": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
        "cloud": '<path d="M7 18h10a4 4 0 0 0 .7-7.9A6 6 0 0 0 6.2 9.2 4.5 4.5 0 0 0 7 18z"/>',
        "chat": '<path d="M4 5h16v10H9l-5 4V5z"/>',
        "plug": '<path d="M9 3v5M15 3v5"/><path d="M6 8h12v3a6 6 0 0 1-12 0V8z"/><path d="M12 17v4"/>',
        "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
        "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
        "trace": '<path d="M4 6h16M4 12h10M4 18h13"/><circle cx="18" cy="12" r="2"/>',
        "fallback": '<path d="M4 12a8 8 0 1 0 3-6.2"/><path d="M4 4v5h5"/>',
        "test": '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4a2 2 0 0 0 1.8-3l-5-9V3"/><path d="M7.5 15h9"/>',
        "bot": '<rect x="4" y="8" width="16" height="11" rx="3"/><path d="M12 4v4"/><circle cx="12" cy="3.5" r="1.2"/>'
               '<circle cx="9" cy="13.5" r="1.3"/><circle cx="15" cy="13.5" r="1.3"/><path d="M2 13v2M22 13v2"/>',
        "gear": '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1'
                'M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
        "warn": '<path d="M12 3l10 18H2L12 3z"/><path d="M12 10v5M12 18v.5"/>',
        "rocket": '<path d="M12 2c4 3 5 8 3 13H9C7 10 8 5 12 2z"/><path d="M9 15l-3 3v-4l3-2M15 15l3 3v-4l-3-2"/><circle cx="12" cy="9" r="1.6"/>',
    }
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">{paths[name]}</svg>')


def mark(ok: bool, size: int = 40) -> str:
    """Status glyph: icon shape + color (never color alone)."""
    if ok:
        return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24"><circle cx="12" cy="12" r="11" fill="{GOOD}"/>'
                '<path d="M7 12.5l3.2 3.2L17 9" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" '
                'stroke-linejoin="round"/></svg>')
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24"><circle cx="12" cy="12" r="11" fill="{CRITICAL}"/>'
            '<path d="M8 8l8 8M16 8l-8 8" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/></svg>')


def bar_path(x, y, w, h, r=4) -> str:
    """Vertical bar with 4px rounded data-end (top), square at the baseline."""
    if h <= 0:
        return ""
    r = min(r, w / 2, h)
    return (f"M{x:.1f},{y + h:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} H{x + w - r:.1f} "
            f"Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{y + h:.1f} Z")


def hbar_path(x, y, w, h, r=4) -> str:
    """Horizontal bar with rounded data-end (right)."""
    if w <= 0:
        return ""
    r = min(r, h / 2, w)
    return (f"M{x:.1f},{y:.1f} H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{y + h - r:.1f} "
            f"Q{x + w:.1f},{y + h:.1f} {x + w - r:.1f},{y + h:.1f} H{x:.1f} Z")


# ============================================================================ hero illustration
def hero_art(w=2304, h=740) -> str:
    rnd = random.Random(7)
    out = [f'<svg class="art" width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">', """
<defs>
  <radialGradient id="gTeal" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#22d3c5" stop-opacity=".55"/>
    <stop offset="1" stop-color="#22d3c5" stop-opacity="0"/></radialGradient>
  <radialGradient id="gOrange" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#ff7a3d" stop-opacity=".55"/>
    <stop offset="1" stop-color="#ff7a3d" stop-opacity="0"/></radialGradient>
  <radialGradient id="gViolet" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#8b5cf6" stop-opacity=".55"/>
    <stop offset="1" stop-color="#8b5cf6" stop-opacity="0"/></radialGradient>
  <linearGradient id="gCloud" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/>
    <stop offset="1" stop-color="#cfe9ff"/></linearGradient>
  <linearGradient id="gCore" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7c3aed"/>
    <stop offset="1" stop-color="#2a78d6"/></linearGradient>
  <linearGradient id="gRack" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#26306b"/>
    <stop offset="1" stop-color="#151a40"/></linearGradient>
  <linearGradient id="gFloor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a78bfa" stop-opacity="0"/>
    <stop offset="1" stop-color="#a78bfa" stop-opacity=".55"/></linearGradient>
</defs>"""]
    # glows
    out.append('<circle cx="1990" cy="250" r="430" fill="url(#gTeal)"/>')
    out.append('<circle cx="1520" cy="690" r="380" fill="url(#gOrange)"/>')
    out.append('<circle cx="1150" cy="130" r="240" fill="url(#gViolet)"/>')
    out.append('<circle cx="250" cy="80" r="380" fill="url(#gViolet)" opacity=".5"/>')
    # stars
    for _ in range(190):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h * 0.82)
        r = rnd.choice([1, 1, 1.4, 1.8, 2.4])
        if x < 1200 and 40 < y < 660:  # keep the title and lede area clean
            continue
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="#fff" opacity="{rnd.uniform(.25, .9):.2f}"/>')
    for x, y in [(1210, 90), (2240, 520), (980, 640), (1720, 60)]:  # sparkles
        out.append(f'<path d="M{x},{y - 14} L{x + 3},{y - 3} L{x + 14},{y} L{x + 3},{y + 3} L{x},{y + 14} '
                   f'L{x - 3},{y + 3} L{x - 14},{y} L{x - 3},{y - 3}Z" fill="#fff" opacity=".85"/>')
    # perspective floor grid (bottom right)
    vx, vy, top, bot = 1760, 540, 580, h
    out.append(f'<g stroke="url(#gFloor)" stroke-width="2" fill="none">')
    for i in range(-16, 17):
        out.append(f'<line x1="{vx + i * 9}" y1="{top}" x2="{vx + i * 120}" y2="{bot}"/>')
    yy = top
    step = 6
    while yy < bot:
        out.append(f'<line x1="900" y1="{yy:.0f}" x2="{w}" y2="{yy:.0f}"/>')
        step *= 1.45
        yy += step
    out.append('</g>')

    # ---- on-prem racks (left of art) --------------------------------------------------
    leds = ["#22d3c5", "#4ade80", "#fbbf24", "#22d3c5", "#f472b6"]
    for i, rx in enumerate([1255, 1355, 1455]):
        ry, rh = 405 + (i % 2) * 18, 250 - (i % 2) * 18
        out.append(f'<rect x="{rx}" y="{ry}" width="86" height="{rh}" rx="10" fill="url(#gRack)" '
                   f'stroke="#5865f2" stroke-width="2.5"/>')
        for k in range(9):
            sy = ry + 16 + k * ((rh - 30) / 9)
            out.append(f'<rect x="{rx + 10}" y="{sy:.0f}" width="66" height="{(rh - 30) / 9 - 6:.0f}" rx="3" '
                       f'fill="#0d1233" stroke="#323c86" stroke-width="1.2"/>')
            out.append(f'<circle cx="{rx + 64}" cy="{sy + 10:.0f}" r="3.4" fill="{leds[(k + i) % 5]}"/>')
            out.append(f'<rect x="{rx + 17}" y="{sy + 8:.0f}" width="30" height="4" rx="2" fill="#323c86"/>')

    # ---- dependency graph floating above the racks -------------------------------------
    cols = ["#22d3c5", "#60a5fa", "#a78bfa", "#fb923c"]
    nodes = []
    for g, (cx, cy) in enumerate([(1300, 280), (1420, 250), (1510, 330), (1370, 355)]):
        for _ in range(4):
            nodes.append((cx + rnd.uniform(-40, 40), cy + rnd.uniform(-28, 28), cols[g]))
    edges = []
    for i, a in enumerate(nodes):
        d = sorted(((math.dist(a[:2], b[:2]), j) for j, b in enumerate(nodes) if j != i))[:2]
        edges += [(i, j) for _, j in d if (j, i) not in edges]
    for i, j in edges:
        a, b = nodes[i], nodes[j]
        out.append(f'<line x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}" stroke="#c7d2fe" '
                   'stroke-width="1.6" opacity=".55"/>')
    for x, y, c in nodes:
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="9" fill="{c}" stroke="#0b1026" stroke-width="2.5"/>')

    # ---- trails + wave capsules flying to the cloud ------------------------------------
    trails = [  # (start, c1, c2, end, color, label, t)
        ((1300, 250), (1350, 60), (1620, 40), (1765, 250), "#22d3c5", "WAVE 0 · EARLY", .5),
        ((1430, 250), (1520, 170), (1650, 160), (1745, 320), "#60a5fa", "WAVE 1", .52),
        ((1510, 335), (1600, 430), (1740, 470), (1900, 412), "#a78bfa", "WAVE 2", .42),
        ((1520, 385), (1700, 600), (2000, 560), (2080, 412), "#fb923c", "WAVE 3 · PCI", .5),
    ]

    def bez(p0, p1, p2, p3, t):
        return tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t ** 2 * c + t ** 3 * d
                     for a, b, c, d in zip(p0, p1, p2, p3))

    for p0, p1, p2, p3, c, label, t in trails:
        d = f"M{p0[0]},{p0[1]} C{p1[0]},{p1[1]} {p2[0]},{p2[1]} {p3[0]},{p3[1]}"
        out.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="22" opacity=".16" stroke-linecap="round"/>')
        out.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="4" stroke-dasharray="2 12" '
                   'stroke-linecap="round" opacity=".95"/>')
        for tt in (t - .22, t - .12, t + .14):
            px, py = bez(p0, p1, p2, p3, tt)
            out.append(f'<circle cx="{px:.0f}" cy="{py:.0f}" r="6" fill="{c}" stroke="#0b1026" stroke-width="2"/>')
        px, py = bez(p0, p1, p2, p3, t)
        tw = 26 + 15.5 * len(label)
        out.append(f'<g transform="translate({px - tw / 2:.0f},{py - 26:.0f})">'
                   f'<rect width="{tw:.0f}" height="52" rx="26" fill="{c}" stroke="#ffffff" stroke-width="3"/>'
                   f'<text x="{tw / 2:.0f}" y="35" text-anchor="middle" font-family="Bahnschrift" font-weight="700" '
                   f'font-size="24" fill="#0b1026" letter-spacing="1">{label}</text></g>')

    # ---- the cloud ------------------------------------------------------------------------
    out.append('<g>')
    out.append('<ellipse cx="1975" cy="300" rx="330" ry="190" fill="#22d3c5" opacity=".18"/>')
    cloud = ('<g fill="url(#gCloud)"><circle cx="1805" cy="300" r="105"/><circle cx="1925" cy="215" r="150"/>'
             '<circle cx="2080" cy="235" r="128"/><circle cx="2180" cy="320" r="90"/>'
             '<rect x="1710" y="300" width="560" height="112" rx="56"/></g>')
    out.append(cloud)
    # instance chips inside the cloud
    chip_cols = [P1, "#1baf7a", "#6250d6", "#2a78d6", "#eb6834"]
    k = 0
    for row in range(3):
        for col in range(6):
            x = 1795 + col * 68 + (row % 2) * 18
            y = 238 + row * 50
            if (row == 0 and col in (0, 5)) or (row == 2 and col == 5):
                continue
            out.append(f'<rect x="{x}" y="{y}" width="56" height="36" rx="7" fill="{chip_cols[k % 5]}" opacity=".9"/>'
                       f'<rect x="{x + 8}" y="{y + 9}" width="24" height="4" rx="2" fill="#fff" opacity=".85"/>'
                       f'<rect x="{x + 8}" y="{y + 19}" width="36" height="4" rx="2" fill="#fff" opacity=".55"/>')
            k += 1
    out.append('<text x="1990" y="200" text-anchor="middle" font-family="Bahnschrift" font-weight="700" '
               'font-size="34" fill="#16204d" letter-spacing="4">AWS CLOUD</text>')
    out.append('</g>')

    # ---- the agent core ---------------------------------------------------------------
    cx, cy, r = 1150, 128, 58
    hexp = " ".join(f"{cx + r * math.cos(math.radians(60 * i - 30)):.0f},{cy + r * math.sin(math.radians(60 * i - 30)):.0f}"
                    for i in range(6))
    out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="112" ry="38" fill="none" stroke="#c4b5fd" stroke-width="2" '
               f'stroke-dasharray="6 8" transform="rotate(-18 {cx} {cy})"/>')
    out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="104" ry="32" fill="none" stroke="#67e8f9" stroke-width="2" '
               f'stroke-dasharray="3 9" transform="rotate(24 {cx} {cy})"/>')
    out.append(f'<polygon points="{hexp}" fill="url(#gCore)" stroke="#fff" stroke-width="4"/>')
    out.append(f'<g transform="translate({cx - 32},{cy - 34}) scale(2.65)">'
               '<g fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
               '<rect x="4" y="8" width="16" height="11" rx="3"/><path d="M12 4v4"/><circle cx="12" cy="3.5" r="1.2"/>'
               '<circle cx="9" cy="13.5" r="1.3" fill="#fff"/><circle cx="15" cy="13.5" r="1.3" fill="#fff"/></g></g>')
    for ox, oy, c in [(1245, 72, "#22d3c5"), (1052, 100, "#fb923c"), (1240, 182, "#a78bfa")]:
        out.append(f'<circle cx="{ox}" cy="{oy}" r="9" fill="{c}" stroke="#fff" stroke-width="2.5"/>')
    out.append(f'<text x="{cx}" y="{cy + 92}" text-anchor="middle" font-family="Bahnschrift" font-size="22" '
               'fill="#e0e7ff" letter-spacing="3">AI AGENTS</text>')
    # beams from the agents to the waves they steer
    for tx, ty in [(1380, 100), (1540, 205)]:
        out.append(f'<line x1="{cx + 60}" y1="{cy + 8}" x2="{tx}" y2="{ty}" stroke="#c4b5fd" stroke-width="2" '
                   'stroke-dasharray="4 8" opacity=".8"/>')
    out.append('</svg>')
    return "".join(out)


# ============================================================================ architecture swimlane
def node(x, y, w, h, kind, title, sub="", title_size=25, sub_size=19) -> str:
    stroke, fill = {"llm": (LLM_C, LLM_F), "tool": (TOOL_C, TOOL_F), "human": (HUM_C, HUM_F)}[kind]
    ic = {"llm": "bot", "tool": "gear", "human": "user"}[kind]
    s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="{fill}" stroke="{stroke}" stroke-width="3"/>',
         f'<g transform="translate({x + 14},{y + 14})">{icon(ic, 30, stroke)}</g>',
         f'<text x="{x + 52}" y="{y + 38}" font-family="Bahnschrift" font-weight="700" font-size="{title_size}" '
         f'fill="{INK}">{esc(title)}</text>']
    for i, line in enumerate(sub.split("\n") if sub else []):
        s.append(f'<text x="{x + 16}" y="{y + 68 + i * (sub_size + 5)}" font-family="Segoe UI Variable Text, Segoe UI" '
                 f'font-size="{sub_size}" fill="{INK2}">{esc(line)}</text>')
    return "".join(s)


def arrow(d, color=INK3, dashed=False, width=3) -> str:
    dash = ' stroke-dasharray="9 7"' if dashed else ""
    return (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round"{dash} '
            f'marker-end="url(#ah{color.strip("#")})"/>')


def elabel(x, y, text, color=INK2, anchor="start", size=19) -> str:
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="Segoe UI Variable Text, Segoe UI" '
            f'font-style="italic" font-size="{size}" fill="{color}" paint-order="stroke" stroke="#fff" '
            f'stroke-width="6" stroke-linejoin="round">{esc(text)}</text>')


def swimlane() -> str:
    W, H = 2100, 452
    o = 60  # lane label column
    LH, GAP = 132, 28
    lanes = [("YOU", HUM_C, "#fff8f3"), ("AGENTS", LLM_C, "#f5f9fe"), ("TOOLS", TOOL_C, "#f7f8fa")]
    s = [f'<svg width="100%" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg"><defs>']
    for c in {INK3, LLM_C, HUM_C, GOOD, TOOL_C}:
        s.append(f'<marker id="ah{c.strip("#")}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5.5" '
                 f'markerHeight="5.5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>')
    s.append('</defs>')
    for i, (label, c, bg) in enumerate(lanes):
        y0 = i * (LH + GAP)
        s.append(f'<rect x="0" y="{y0}" width="{W}" height="{LH}" rx="18" fill="{bg}"/>')
        s.append(f'<rect x="0" y="{y0}" width="{o - 12}" height="{LH}" rx="14" fill="{c}"/>')
        s.append(f'<text transform="translate({(o - 12) / 2 + 7},{y0 + LH / 2}) rotate(-90)" text-anchor="middle" '
                 f'font-family="Bahnschrift" font-weight="700" font-size="19" letter-spacing="2" fill="#fff">{label}</text>')
    X = lambda v: o + v  # noqa: E731
    nh = 112
    hy, ly, ty = 10, LH + GAP + 10, 2 * (LH + GAP) + 10
    mid = nh / 2
    # --- nodes
    s.append(node(X(0), hy, 250, nh, "human", "Your request", "“Keep waves under 3 TB,\nmove CRM early…”"))
    s.append(node(X(40), ly, 330, nh, "llm", "Constraint Agent", "grounds app & server names\nin the data; asks if unclear"))
    s.append(node(X(320), hy, 240, nh, "human", "You confirm", "nothing is planned\nbefore you do"))
    cx0, cw = X(430), 570
    s.append(f'<rect x="{cx0}" y="{ty}" width="{cw}" height="{nh}" rx="16" fill="{TOOL_F}" stroke="{TOOL_C}" stroke-width="3"/>')
    steps = [("Clean", "data"), ("Graph", "Neo4j GDS"), ("Size &", "price · AWS"), ("Risk", "score"), ("Waves", "packing")]
    sw = (cw - 24) / 5
    for i, (a1, b1) in enumerate(steps):
        x0 = cx0 + 12 + i * sw
        pts = (f"{x0},{ty + 12} {x0 + sw - 14},{ty + 12} {x0 + sw},{ty + mid} {x0 + sw - 14},{ty + nh - 12} "
               f"{x0},{ty + nh - 12} {x0 + (14 if i else 0)},{ty + mid}")
        s.append(f'<polygon points="{pts}" fill="#fff" stroke="{TOOL_C}" stroke-width="2"/>')
        s.append(f'<text x="{x0 + sw / 2 + 3:.0f}" y="{ty + 52}" text-anchor="middle" font-family="Bahnschrift" '
                 f'font-weight="700" font-size="22" fill="{INK}">{esc(a1)}</text>')
        s.append(f'<text x="{x0 + sw / 2 + 3:.0f}" y="{ty + 77}" text-anchor="middle" '
                 f'font-family="Segoe UI Variable Text, Segoe UI" font-size="17" fill="{INK2}">{esc(b1)}</text>')
    vx, vw = X(1040), 190
    s.append(f'<rect x="{vx}" y="{ty}" width="{vw}" height="{nh}" rx="16" fill="{INK}" stroke="{INK}" stroke-width="3"/>')
    s.append(f'<g transform="translate({vx + 14},{ty + 14})">{icon("shield", 30, "#fff")}</g>')
    s.append(f'<text x="{vx + 52}" y="{ty + 38}" font-family="Bahnschrift" font-weight="700" font-size="25" fill="#fff">Validate</text>')
    s.append(f'<text x="{vx + 16}" y="{ty + 70}" font-family="Segoe UI Variable Text, Segoe UI" font-size="19" fill="#cfd3e0">hard-rules gate:</text>')
    s.append(f'<text x="{vx + 16}" y="{ty + 94}" font-family="Segoe UI Variable Text, Segoe UI" font-size="19" fill="#cfd3e0">blocks bad plans</text>')
    s.append(node(X(990), ly, 275, nh, "llm", "Repair Agent", "ReAct loop resizes\nservers via safe tools"))
    s.append(node(X(1335), ly, 265, nh, "llm", "Review drafter", "explains each exception\n+ suggests an action"))
    s.append(node(X(1335), hy, 265, nh, "human", "Human review", "approve · exclude ·\nreject"))
    s.append(node(X(1680), ly, 330, nh, "llm", "Explainers", "risk & wave rationale,\nfact-checked vs. the plan"))
    s.append(node(X(1680), ty, 330, nh, "tool", "Export & audit", "plan.csv · cost report ·\ntrace of every call"))
    s.append(node(X(1680), hy, 330, nh, "human", "You approve", "then chat with the plan\nvia “Ask the plan”"))
    # --- arrows
    s.append(arrow(f"M{X(70)},{hy + nh} V{ly - 6}", HUM_C))
    s.append(elabel(X(82), hy + nh + 26, "chat"))
    s.append(arrow(f"M{X(300)},{ly} V{hy + nh + 6}", LLM_C))
    s.append(elabel(X(176), hy + nh + 26, "proposes", anchor="start"))
    s.append(arrow(f"M{X(560)},{hy + mid} H{X(615)} V{ty - 6}", HUM_C))
    s.append(elabel(X(627), ly + mid + 6, "confirmed"))
    s.append(arrow(f"M{cx0 + cw},{ty + mid} H{vx - 6}", TOOL_C))
    s.append(arrow(f"M{X(1085)},{ty} V{ly + nh + 6}", INK3))
    s.append(elabel(X(1073), ty - 10, "repairable", anchor="end"))
    s.append(arrow(f"M{X(1185)},{ly + nh} V{ty - 6}", LLM_C))
    s.append(elabel(X(1197), ty - 10, "re-price"))
    s.append(arrow(f"M{vx + vw},{ty + 28} H{X(1420)} V{ly + nh + 6}", INK3))
    s.append(elabel(X(1432), ty - 10, "needs a person"))
    s.append(arrow(f"M{X(1520)},{ly} V{hy + nh + 6}", LLM_C))
    s.append(arrow(f"M{X(1335)},{hy + mid} H{X(1300)} V{ty + 12} H{vx + vw + 6}", HUM_C, dashed=True))
    s.append(elabel(X(1290), hy + mid - 12, "decisions", anchor="end"))
    s.append(arrow(f"M{vx + vw},{ty + 84} H{X(1640)} V{ly + mid} H{X(1680) - 6}", GOOD, width=3.5))
    s.append(elabel(X(1470), ty + nh - 2, "passed ✓", color=GOOD, size=20))
    s.append(arrow(f"M{X(1845)},{ly + nh} V{ty - 6}", LLM_C))
    s.append(arrow(f"M{X(2010)},{ty + mid} H{X(2028)} V{hy + mid} H{X(2010) + 6}", TOOL_C))
    s.append('</svg>')
    return "".join(s)


# ============================================================================ charts
def chart_early(summary: dict) -> str:
    ds = [("D1", "D1", "50 servers"), ("D2", "D2", "83"), ("D3_30", "D3·30", "30"), ("D3_100", "D3·100", "100")]
    systems = [("P1", P1), ("B1", B1), ("B0", B0)]
    W, H, l, r, t, b = 640, 352, 70, 10, 30, 74
    pw, ph = W - l - r, H - t - b
    gw = pw / len(ds)
    bw, gap = 40, 3
    s = [f'<svg width="100%" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI Variable Text, Segoe UI">']
    for v in (0, 25, 50, 75, 100):
        y = t + ph * (1 - v / 100)
        s.append(f'<line x1="{l}" x2="{W - r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="{2 if v == 0 else 1.5}"/>')
        s.append(f'<text x="{l - 12}" y="{y + 7:.1f}" text-anchor="end" font-size="20" fill="{INK3}">{v}%</text>')
    for i, (key, lab, sub) in enumerate(ds):
        gx = l + i * gw + (gw - (3 * bw + 2 * gap)) / 2
        for j, (sysname, col) in enumerate(systems):
            v = summary[f"{key}|{sysname}"]["early_satisfied_pct"] or 0
            x = gx + j * (bw + gap)
            hh = ph * v / 100
            y = t + ph - hh
            if hh > 0:
                s.append(f'<path d="{bar_path(x, y, bw, hh)}" fill="{col}"/>')
            else:
                s.append(f'<rect x="{x}" y="{t + ph - 3}" width="{bw}" height="3" rx="1.5" fill="{col}"/>')
            txt = f"{v:.0f}" if v == int(v) else f"{v:.1f}"
            s.append(f'<text x="{x + bw / 2:.1f}" y="{y - 8:.1f}" text-anchor="middle" font-size="19" '
                     f'font-weight="{700 if sysname == "P1" else 400}" fill="{INK if sysname == "P1" else INK2}">{txt}</text>')
        s.append(f'<text x="{l + i * gw + gw / 2:.1f}" y="{t + ph + 34}" text-anchor="middle" font-size="22" '
                 f'font-weight="700" fill="{INK}">{lab}</text>')
        s.append(f'<text x="{l + i * gw + gw / 2:.1f}" y="{t + ph + 60}" text-anchor="middle" font-size="18" '
                 f'fill="{INK3}">{sub}</text>')
    s.append('</svg>')
    return "".join(s)


def chart_agents(qa: dict, ce: dict) -> str:
    p1, b0 = qa["P1"], qa["B0-style"]
    ce_pct = ce.get("overall_accuracy_pct") or ce.get("accuracy_pct") or 96.8
    rows = [
        (f"Constraint Agent: {ce['cases']} chat requests understood", [("P1", ce_pct, P1)], 85.0),
        (f"Ask-the-plan ({p1['questions']} questions): correct rows", [("P1", p1["rows_correct_pct"], P1),
                                                                     ("B0", b0["rows_correct_pct"], B0)], None),
        ("Ask-the-plan: queries that errored (lower = better)", [("P1", p1["query_error_rate_pct"], P1),
                                                                 ("B0", b0["query_error_rate_pct"], B0)], None),
    ]
    W, l, r = 640, 6, 92
    pw = W - l - r
    bh, gap = 30, 3
    y = 2
    s = []
    for label, bars, target in rows:
        s.append(f'<text x="{l}" y="{y + 24}" font-size="22" font-weight="700" fill="{INK}">{esc(label)}</text>')
        y += 36
        y0 = y
        for name, v, col in bars:
            w = pw * v / 100
            if w > 0:
                s.append(f'<path d="{hbar_path(l, y, w, bh)}" fill="{col}"/>')
            else:
                s.append(f'<rect x="{l}" y="{y}" width="3" height="{bh}" rx="1.5" fill="{col}"/>')
            tag = "P1 (ours)" if name == "P1" else "B0-style chain"
            s.append(f'<text x="{l + max(w, 3) + 10:.1f}" y="{y + 23}" font-size="21" font-weight="{700 if name == "P1" else 400}" '
                     f'fill="{INK if name == "P1" else INK2}">{v:.1f}%</text>')
            if name != "P1" or len(bars) > 1:
                s.append(f'<text x="{l + 10}" y="{y + 21}" font-size="17" fill="#fff" font-weight="600">'
                         f'{"" if w < 150 else tag}</text>')
            y += bh + gap
        if target is not None:
            tx = l + pw * target / 100
            s.append(f'<line x1="{tx:.1f}" x2="{tx:.1f}" y1="{y0 - 8}" y2="{y - gap + 8}" stroke="{INK}" '
                     'stroke-width="2.5" stroke-dasharray="5 4"/>')
            s.append(f'<text x="{tx - 8:.1f}" y="{y + 16}" text-anchor="end" font-size="18" fill="{INK2}">'
                     f'Milestone 1 target {target:.0f}%</text>')
            y += 20
        y += 18
    H = y
    return (f'<svg width="100%" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" '
            f'font-family="Segoe UI Variable Text, Segoe UI">' + "".join(s) + '</svg>')


def chart_waves(waves: pd.DataFrame, limit=3000.0) -> str:
    W, H, l, r, t, b = 500, 286, 58, 6, 34, 40
    pw, ph = W - l - r, H - t - b
    ymax = 6000.0
    n = len(waves)
    slot = pw / n
    bw = min(34, slot - 8)
    s = [f'<svg width="100%" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI Variable Text, Segoe UI">']
    for v in (0, 2000, 4000, 6000):
        y = t + ph * (1 - v / ymax)
        s.append(f'<line x1="{l}" x2="{W - r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="{2 if v == 0 else 1.5}"/>')
        s.append(f'<text x="{l - 8}" y="{y + 6:.1f}" text-anchor="end" font-size="17" fill="{INK3}">{v / 1000:.0f} TB</text>')
    for i, row in enumerate(waves.itertuples()):
        x = l + i * slot + (slot - bw) / 2
        over = row.gb > limit + 1e-6
        col = CRITICAL if over else P1
        hh = ph * min(row.gb, ymax) / ymax
        y = t + ph - hh
        s.append(f'<path d="{bar_path(x, y, bw, hh)}" fill="{col}"/>')
        if row.gb > ymax:  # axis break: this group is far above the axis
            s.append(f'<path d="M{x - 4},{y + 26} l{bw / 2 + 4},-9 l{bw / 2 + 4},9" fill="none" stroke="#fff" stroke-width="6"/>')
            s.append(f'<text x="{x + bw / 2:.1f}" y="{y - 8:.1f}" text-anchor="middle" font-size="17" font-weight="700" '
                     f'fill="{INK}">45 TB ↑</text>')
        s.append(f'<text x="{x + bw / 2:.1f}" y="{t + ph + 26}" text-anchor="middle" font-size="17" fill="{INK2}">W{int(row.Wave_ID)}</text>')
        if i == 0 and row.early:
            s.append(f'<text x="{x + bw / 2:.1f}" y="{y - 10:.1f}" text-anchor="middle" font-size="16" font-weight="700" '
                     f'fill="{INK}" paint-order="stroke" stroke="#fff" stroke-width="6">early</text>')
    ly = t + ph * (1 - limit / ymax)
    s.append(f'<line x1="{l}" x2="{W - r}" y1="{ly:.1f}" y2="{ly:.1f}" stroke="{INK}" stroke-width="2.5" stroke-dasharray="8 6"/>')
    s.append('</svg>')
    return "".join(s)


def qr_svg(url: str, size=210) -> str:
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=1)
    svg = img.to_string(encoding="unicode")
    svg = svg.replace("<svg ", f'<svg width="{size}" height="{size}" ', 1)
    return svg[svg.find("<svg"):]


# ============================================================================ page
CSS = """
@page { size: 24in 36in; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; width: 2304px; height: 3456px; }
body { background: #eceef6; color: #121626; font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; overflow: hidden; position: relative; }
h1, h2, h3, .disp { font-family: "Bahnschrift", "Segoe UI", sans-serif; }
.hero { position: absolute; left: 0; top: 0; width: 2304px; height: 740px; overflow: hidden; color: #fff;
  background: linear-gradient(118deg, #060a1c 0%, #101554 38%, #2a1468 66%, #0b2a52 100%); }
.hero .art { position: absolute; left: 0; top: 0; }
.titleblock { position: absolute; left: 72px; top: 54px; width: 1120px; }
.chips { display: flex; gap: 14px; flex-wrap: wrap; }
.chip { font: 600 24px "Bahnschrift"; letter-spacing: 2px; padding: 9px 20px; border-radius: 99px;
  background: rgba(255,255,255,.1); border: 2px solid rgba(255,255,255,.35); color: #e0e7ff; }
.chip.hot { background: #22d3c5; color: #06202a; border-color: #22d3c5; }
h1 { font-size: 116px; line-height: .96; margin: 26px 0 0; font-weight: 700; letter-spacing: -1px; }
h1 .accent { color: #5eead4; } h1 .accent2 { color: #c4b5fd; }
.lede { font-size: 35px; line-height: 1.3; color: #dbe2ff; margin: 24px 0 0; width: 1010px; }
.lede b { color: #fff; }
.team { margin-top: 22px; font: 600 30px "Bahnschrift"; color: #fff; letter-spacing: .5px; }
.team span { color: #8b93c7; margin: 0 12px; }

.stats { position: absolute; left: 64px; right: 64px; top: 656px; display: grid;
  grid-template-columns: repeat(5, 1fr); gap: 26px; }
.stat { background: #fff; border-radius: 26px; padding: 22px 28px 22px; box-shadow: 0 10px 30px rgba(16,21,84,.18);
  border-top: 10px solid var(--c); min-height: 192px; }
.stat .num { font: 700 84px/1 "Bahnschrift"; color: #121626; letter-spacing: -1px; }
.stat .num small { font-size: 44px; color: #4a4f63; }
.stat .cap { font-size: 25px; line-height: 1.25; color: #2b3044; margin-top: 10px; }
.stat .cap em { font-style: normal; color: #7b8094; }

.grid { position: absolute; left: 64px; right: 64px; top: 880px; display: grid;
  grid-template-columns: repeat(3, 1fr); grid-template-rows: 522px 600px 522px 594px 168px; gap: 28px 36px; }
.panel { background: #fff; border-radius: 28px; padding: 30px 38px; box-shadow: 0 6px 22px rgba(16,21,84,.08);
  position: relative; overflow: hidden; }
.span2 { grid-column: span 2; } .span3 { grid-column: span 3; }
.panel h2 { font-size: 44px; margin: 0 0 12px; display: flex; align-items: center; gap: 16px; letter-spacing: -.3px; }
.panel h2 .n { width: 56px; height: 56px; border-radius: 16px; display: inline-flex; align-items: center;
  justify-content: center; color: #fff; font-size: 32px; flex: none; }
.panel p, .panel li { font-size: 28px; line-height: 1.32; margin: 0; }
.sub { font-size: 24px; color: #4a4f63; line-height: 1.3; }
.muted { color: #7b8094; }
.rowicon { display: flex; gap: 18px; align-items: center; margin: 13px 0 0; }
.rowicon .ic { width: 56px; height: 56px; border-radius: 16px; display: flex; align-items: center;
  justify-content: center; flex: none; }
.rowicon p { font-size: 26px; line-height: 1.28; }
.callout { margin-top: 16px; border-radius: 18px; padding: 16px 20px; font-size: 24px; line-height: 1.3;
  background: #fff1f1; border-left: 8px solid #d03b3b; color: #3b1a1a; }
.callout b { color: #9c1f1f; }

.duo { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 8px; }
.duo .box { border-radius: 18px; padding: 16px 20px; }
.duo h3 { margin: 0 0 8px; font-size: 29px; display: flex; gap: 10px; align-items: center; }
.duo ul { margin: 0; padding-left: 26px; } .duo li { font-size: 25px; line-height: 1.32; }
.legend { display: flex; gap: 24px; flex-wrap: wrap; font-size: 23px; color: #2b3044; margin: 0 0 6px; }
.h2legend { margin: 0 0 0 auto; font: 400 22px "Segoe UI Variable Text", "Segoe UI"; gap: 22px; }
.legend i { display: inline-block; width: 22px; height: 22px; border-radius: 5px; margin-right: 9px; vertical-align: -3px; }
.legend .ring { border-radius: 6px; border: 3px solid; background: #fff; }

table.score { border-collapse: separate; border-spacing: 0 7px; width: 100%; margin-top: 2px; }
table.score th { font: 700 24px "Bahnschrift"; color: #4a4f63; text-align: center; padding: 0 4px; }
table.score th:first-child { text-align: left; }
table.score td { text-align: center; padding: 4px 0; background: #f6f7fb; }
table.score td:first-child { text-align: left; padding-left: 16px; border-radius: 14px 0 0 14px; font: 700 25px "Bahnschrift"; }
table.score td:last-child { border-radius: 0 14px 14px 0; }
table.score td .sw { display: inline-block; width: 16px; height: 16px; border-radius: 4px; margin-right: 10px; }
table.score svg { vertical-align: middle; }

.demo { display: grid; grid-template-columns: 1fr 1.24fr 1fr; gap: 26px; margin-top: 2px; }
.step { font: 700 22px "Bahnschrift"; letter-spacing: 2px; color: #7b8094; margin-bottom: 9px; }
.bubble { border-radius: 20px; padding: 13px 18px; font-size: 23px; line-height: 1.3; margin-bottom: 11px; }
.bubble.user { background: #fdefe7; border: 2px solid #f5c6ad; border-top-right-radius: 6px; }
.bubble.bot { background: #e9f2fd; border: 2px solid #bcd6f6; border-top-left-radius: 6px; }
.bubble .who { font: 700 19px "Bahnschrift"; letter-spacing: 1.5px; display: block; margin-bottom: 4px; }
.kv { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.kv span { background: #fff; border: 2px solid #bcd6f6; border-radius: 10px; padding: 3px 10px; font-size: 19px; }
.kv span.confirm { display: inline-block; background: #121626; color: #fff; font: 700 19px "Bahnschrift"; padding: 4px 12px;
  border-radius: 10px; letter-spacing: 1px; border-color: #121626; }
pre.code { font: 19px/1.32 Consolas, monospace; background: #0f1430; color: #c7d2fe; border-radius: 14px;
  padding: 12px 14px; margin: 0 0 12px; white-space: pre-wrap; }
pre.code .k { color: #5eead4; } pre.code .s { color: #fbbf24; }

.feat { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 22px; margin-top: 6px; }
.feat .f { display: flex; gap: 14px; align-items: flex-start; }
.feat .f .ic { width: 50px; height: 50px; border-radius: 14px; flex: none; display: flex; align-items: center; justify-content: center; }
.feat .f p { font-size: 23px; line-height: 1.28; }
.feat .f b { font-family: Bahnschrift; font-size: 25px; }
.prov { display: flex; gap: 10px; flex-wrap: wrap; margin: 10px 0 2px; }
.prov span { font: 700 22px "Bahnschrift"; padding: 8px 16px; border-radius: 12px; color: #fff; letter-spacing: .5px; }
ul.tight { margin: 4px 0 0; padding-left: 28px; } ul.tight li { font-size: 25px; line-height: 1.32; margin-bottom: 6px; }
.stack { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; }
.stack span { font: 600 21px "Bahnschrift"; padding: 6px 14px; border-radius: 10px; background: #eef0f8; color: #2b3044;
  border: 2px solid #dfe2ee; }
.footer { display: flex; align-items: center; gap: 34px; background: linear-gradient(118deg, #060a1c, #101554 50%, #2a1468);
  color: #fff; }
.footer { padding: 14px 34px !important; }
.footer .qr { background: #fff; border-radius: 14px; padding: 6px; flex: none; }
.footer h3 { font-size: 36px; margin: 0 0 0; }
.footer p { font-size: 25px; color: #dbe2ff; }
"""


def build() -> str:
    R = load_results()
    S, qa, ce, waves = R["summary"], R["qa"], R["ce"], R["waves"]
    datasets = ["D1", "D2", "D3_30", "D3_100"]
    valid = {sysn: [bool(S[f"{d}|{sysn}"]["valid_plan"]) for d in datasets] for sysn in ("P1", "B1", "B0")}
    p1_runs = [S[f"{d}|P1"] for d in datasets]
    total_runs = sum(r["runs"] for r in p1_runs)
    valid_runs = sum(round(r["runs"] * r.get("valid_rate_pct", 100) / 100) for r in p1_runs)
    undersized_fixed = sum(S[f"{d}|B1"]["undersized"] for d in datasets)
    ce_pct = ce.get("overall_accuracy_pct") or ce.get("accuracy_pct") or 96.8
    b1_early = [S[f"{d}|B1"]["early_satisfied_pct"] for d in datasets]

    def score_row(name, label, col):
        cells = "".join(f'<td>{mark(ok, 42)}</td>' for ok in valid[name])
        return f'<tr><td><span class="sw" style="background:{col}"></span>{label}</td>{cells}</tr>'

    body = f"""
<div class="hero">
  {hero_art()}
  <div class="titleblock">
    <div class="chips"><span class="chip hot">CSE 598 · GROUP 02</span><span class="chip">ARIZONA STATE UNIVERSITY</span>
      <span class="chip">FALL 2026</span></div>
    <h1>Agentic Cloud<br><span class="accent">Migration</span> <span class="accent2">Planner</span></h1>
    <p class="lede">A team of <b>AI agents</b> working with <b>verified tools</b> turns a raw server inventory and one sentence
      of intent into a <b>validated, explained AWS migration plan</b>, wave by wave.</p>
    <div class="team">Chaitanya Muzumdar<span>•</span>Dhruvik Asmani<span>•</span>Tejas Uttare<span>•</span>Vraj Chaudhari</div>
  </div>
</div>

<div class="stats">
  <div class="stat" style="--c:{P1}"><div class="num">100%</div>
    <div class="cap">early-migration requests placed on time <em>(baselines: 0–{max(b1_early):.0f}%)</em></div></div>
  <div class="stat" style="--c:{GOOD}"><div class="num">4<small> / 4</small></div>
    <div class="cap">datasets meeting every hard requirement <em>(baselines: 0 / 4)</em></div></div>
  <div class="stat" style="--c:#6250d6"><div class="num">{ce_pct:.1f}%</div>
    <div class="cap">of plain-English requests understood <em>(target 85%)</em></div></div>
  <div class="stat" style="--c:{B1}"><div class="num">{qa['P1']['rows_correct_pct']:.1f}%</div>
    <div class="cap">questions answered correctly by “Ask the plan” <em>(baseline {qa['B0-style']['rows_correct_pct']:.1f}%)</em></div></div>
  <div class="stat" style="--c:{B0}"><div class="num">{valid_runs}<small> / {total_runs}</small></div>
    <div class="cap">repeat runs valid, with identical plans per dataset</div></div>
</div>

<div class="grid">
  <!-- row 1 ---------------------------------------------------------------------------------- -->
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
    <div class="rowicon"><div class="ic" style="background:#fff1f1">{icon('cloud', 36, CRITICAL)}</div>
      <p>picked <b>Azure, not AWS</b>, on 3 of 4</p></div>
    <div class="rowicon"><div class="ic" style="background:#fff1f1">{icon('flag', 36, CRITICAL)}</div>
      <p>honored <b>0%</b> of early requests</p></div>
    <div class="rowicon"><div class="ic" style="background:#fff1f1">{icon('warn', 36, CRITICAL)}</div>
      <p>left waves over 3 TB <b>unreported</b></p></div>
    <div class="callout"><b>Our fix:</b> agents act only through guarded tools, behind a validation gate, with a human in the loop.</div>
  </div>

  <!-- row 2: architecture ---------------------------------------------------------------------- -->
  <div class="panel span3">
    <h2><span class="n" style="background:{P1}">3</span>How it works
      <span style="font:400 25px 'Segoe UI Variable Text';color:#4a4f63;margin-left:6px">a LangGraph supervisor routes every step</span>
      <span class="legend h2legend">
      <span><i class="ring" style="border-color:{HUM_C};background:{HUM_F}"></i>Human decision</span>
      <span><i class="ring" style="border-color:{LLM_C};background:{LLM_F}"></i>LLM agent (+ “Ask the plan” Q&amp;A)</span>
      <span><i class="ring" style="border-color:{TOOL_C};background:{TOOL_F}"></i>Deterministic tool</span></span></h2>
    {swimlane()}
  </div>

  <!-- row 3: results ------------------------------------------------------------------------------ -->
  <div class="panel">
    <h2><span class="n" style="background:{GOOD}">4</span>Hard requirements met</h2>
    <p class="sub" style="font-size:23px">0 dependency violations · no unreported wave &gt; 3 TB · no undersized or non-AWS server · early requests on time</p>
    <table class="score">
      <tr><th>System</th><th>D1</th><th>D2</th><th>D3·30</th><th>D3·100</th></tr>
      {score_row('P1', 'P1 (ours)', P1)}{score_row('B1', 'B1 greedy', B1)}{score_row('B0', 'B0 stakeholder', B0)}
    </table>
    <p class="sub" style="margin-top:6px">Repair Agent fixed all <b>{undersized_fixed}</b> undersized servers that B1 left.</p>
  </div>

  <div class="panel">
    <h2><span class="n" style="background:{P1}">5</span>Early requests on time</h2>
    <div class="legend"><span><i style="background:{P1}"></i>P1 (ours)</span><span><i style="background:{B1}"></i>B1 greedy</span>
      <span><i style="background:{B0}"></i>B0 stakeholder</span></div>
    {chart_early(S)}
  </div>

  <div class="panel">
    <h2><span class="n" style="background:#6250d6">6</span>Agent accuracy</h2>
    <div class="legend"><span><i style="background:{P1}"></i>P1 agents</span><span><i style="background:{B0}"></i>B0-style GraphCypherQAChain</span></div>
    {chart_agents(qa, ce)}
  </div>

  <!-- row 4: demo + production ------------------------------------------------------------------------ -->
  <div class="panel span2">
    <h2><span class="n" style="background:{B1}">7</span>Live demo: one sentence → a plan you can question</h2>
    <div class="demo">
      <div>
        <div class="step">① ASK &amp; CONFIRM</div>
        <div class="bubble user"><span class="who" style="color:{HUM_C}">YOU</span>Keep each wave under 3 TB, move the CRM and the
          payment gateway apps early, and start with a small low-risk pilot wave.</div>
        <div class="bubble bot"><span class="who" style="color:{LLM_C}">CONSTRAINT AGENT</span>Here is what I understood:
          <div class="kv"><span>AWS · 3,000 GB / wave</span><span>early: CRM, Payment_Gateway</span>
            <span>pilot ≤ 5 servers</span><span class="confirm">✓ YOU CONFIRM</span></div></div>
      </div>
      <div>
        <div class="step">② GET A VALIDATED PLAN (D1)</div>
        <div class="legend" style="font-size:20px;gap:6px 16px"><span><i style="background:{P1}"></i>within limit</span>
          <span><i style="background:{CRITICAL}"></i>indivisible, human-approved</span>
          <span><i style="background:none;border-top:3px dashed {INK};height:0;border-radius:0;vertical-align:5px"></i>3,000 GB limit</span></div>
        {chart_waves(waves)}
        <p class="sub" style="font-size:21px">50 servers → 10 waves, each with a fact-checked explanation.</p>
      </div>
      <div>
        <div class="step">③ ASK THE PLAN</div>
        <div class="bubble user"><span class="who" style="color:{HUM_C}">YOU</span>Which servers depend on erp&#8209;app&#8209;01?</div>
        <pre class="code"><span class="k">MATCH</span> (s:Server)
  -[:COMMUNICATES_WITH]->
  (x {{hostname: <span class="s">'erp-app-01'</span>}})
<span class="k">RETURN</span> s.hostname</pre>
        <div class="bubble bot"><span class="who" style="color:{LLM_C}">ASK-THE-PLAN AGENT</span>erp&#8209;web&#8209;01 and erp&#8209;web&#8209;02
          depend on erp&#8209;app&#8209;01.</div>

      </div>
    </div>
  </div>

  <div class="panel">
    <h2><span class="n" style="background:{INK}">8</span>Built for production</h2>
    <p style="font-size:25px"><b>Bring your own model:</b> one dropdown switches every agent; keys stay in session memory.</p>
    <div class="prov"><span style="background:#8c1d40">ASU Voyager</span><span style="background:#10a37f">OpenAI</span>
      <span style="background:#2a78d6">Google Gemini</span><span style="background:#e47911">Amazon Bedrock</span></div>
    <div class="feat" style="margin-top:14px">
      <div class="f"><div class="ic" style="background:#e9f2fd">{icon('lock', 30, P1)}</div><p><b>Guardrails</b><br>schemas, read-only queries, fact-checks</p></div>
      <div class="f"><div class="ic" style="background:#fdefe7">{icon('user', 30, B1)}</div><p><b>Human in the loop</b><br>confirm, review, approve</p></div>
      <div class="f"><div class="ic" style="background:#e6f7f0">{icon('trace', 30, "#13865d")}</div><p><b>Full audit trail</b><br>every LLM &amp; tool call traced</p></div>
      <div class="f"><div class="ic" style="background:#efedfc">{icon('fallback', 30, "#6250d6")}</div><p><b>Degrades gracefully</b><br>rule-only, networkx, SQLite</p></div>
    </div>
    <p class="sub" style="margin-top:12px">58 automated tests · runs on a laptop, Docker optional</p>
  </div>

  <!-- row 5: limits + footer ------------------------------------------------------------------------- -->
  <div class="panel" style="padding:20px 32px">
    <h2 style="font-size:34px;margin-bottom:6px"><span class="n" style="background:{INK3};width:44px;height:44px;font-size:24px">9</span>Limits &amp; next steps</h2>
    <ul class="tight" style="margin-top:0">
      <li style="font-size:23px;margin-bottom:2px">Compute-only list prices; savings are illustrative</li>
      <li style="font-size:23px;margin-bottom:0">Next: transfer-time model, multi-region pricing</li>
    </ul>
  </div>
  <div class="panel span2 footer">
    <div class="qr">{qr_svg(REPO_URL, 140)}</div>
    <div style="flex:1">
      <h3>Scan for the code, data &amp; evaluation</h3>
      <p>{REPO_URL.replace('https://', '')}</p>
      <div class="stack"><span>LangGraph</span><span>LangChain</span><span>Neo4j + GDS</span><span>networkx</span>
        <span>Streamlit</span><span>pandas</span><span>pydantic</span><span>SQLite</span></div>
    </div>
  </div>
</div>
"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Agentic Cloud Migration Planner · Group 02</title><style>{CSS}</style></head><body>{body}</body></html>"""


# ============================================================================ render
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


def render() -> None:
    OUT_HTML.write_text(build(), encoding="utf-8")
    OUT_PDF.unlink(missing_ok=True)
    subprocess.run([browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--run-all-compositor-stages-before-draw", "--virtual-time-budget=4000",
                    f"--print-to-pdf={OUT_PDF}", OUT_HTML.as_uri()], check=True, capture_output=True, timeout=180)
    from pypdf import PdfReader
    reader = PdfReader(str(OUT_PDF))
    box = reader.pages[0].mediabox
    print(f"PDF: {OUT_PDF}  pages={len(reader.pages)}  size={float(box.width) / 72:.2f} x {float(box.height) / 72:.2f} in")
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(OUT_PDF))
    img = pdf[0].render(scale=1.0).to_pil()  # 72 dpi preview
    img.save(OUT_PNG)
    print(f"Preview: {OUT_PNG} {img.size}")


if __name__ == "__main__":
    render()
