/* CloMap's pixel Dodo: a small companion that lives in the corner of the planner workspace.
   The sprite is rasterized from simple shapes into a pixel grid with an automatic 1-px outline, so every pose
   (blink, flap, peck, look up) is a parameter change, not a hand-typed bitmap. Rendered as one SVG path per
   colour per frame. Listens for "clomap:activity" events from app.js; never calls the backend. */
"use strict";

(() => {
  const W = 31, H = 26;                      // sprite grid (dodo faces right)
  const STAGE_W = 48, STAGE_H = 34;          // dodo + cloud blocks + the little cloud they migrate to
  const DODO_Y = 8;                          // sprite offset inside the stage
  const PAL = {
    K: "#1b2433", B: "#8e9bb0", S: "#6e7b91", L: "#bac4d3", G: "#748298", H: "#a7b2c4",
    W: "#e6ebf2", Y: "#d7c48a", y: "#b9a66c", T: "#8a7742", E: "#f8fafc", P: "#0b0f17", F: "#d9a441", f: "#b9862c",
  };

  const ell = (cx, cy, rx, ry) => (x, y) => ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1;
  const poly = (pts) => (x, y) => {                       // point in polygon (even-odd)
    let inside = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const [xi, yi] = pts[i], [xj, yj] = pts[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  };
  const rect = (x0, y0, x1, y1) => (x, y) => x >= x0 && x < x1 && y >= y0 && y < y1;

  function raster({ hx = 0, hy = 0, wing = "rest", eye = "open" } = {}) {
    const g = Array.from({ length: H }, () => Array(W).fill("."));
    const paint = (test, ch, cond = () => true) => {
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (test(x + 0.5, y + 0.5) && cond(x, y)) g[y][x] = ch;
    };
    // curly tail tuft (behind the body)
    [[4.4, 10.4, 1.5, 2.3], [2.7, 12.2, 1.4, 1.9], [6.2, 9.0, 1.3, 2.0]].forEach(([cx, cy, rx, ry]) => paint(ell(cx, cy, rx, ry), "W"));
    // legs + feet
    paint(rect(10, 21, 12, 24), "F"); paint(rect(15, 21, 17, 24), "F");
    paint(rect(9, 23, 13, 24), "f"); paint(rect(14, 23, 18, 24), "f");
    // plump body with belly highlight and shading
    const body = ell(12.6, 15.6, 8.4, 6.8);
    paint(body, "B");
    paint(body, "S", (x, y) => y >= 19.6 || x <= 5);
    paint(ell(14.6, 18.2, 4.6, 2.9), "L", (x, y) => body(x + 0.5, y + 0.5) && y < 20);
    // short neck: drawn at rest and at the head offset so a pecking head stays attached
    paint(ell(17.0, 11.4, 3.4, 3.2), "B");
    if (hx || hy) paint(ell(17.0 + hx * 0.6, 11.4 + hy * 0.6, 3.4, 3.2), "B");
    // big head
    paint(ell(18.6 + hx, 7.4 + hy, 4.3, 4.1), "B");
    // massive hooked beak: bulbous upper mandible, dark hooked tip pointing down
    const beak = poly([[21.4, 5.0], [24.5, 4.6], [27.3, 5.4], [28.9, 7.2], [29.3, 9.4], [28.5, 11.3], [27.6, 10.3], [26.6, 9.5],
      [24.8, 9.7], [22.4, 10.1], [21.2, 8.6]].map(([x, y]) => [x + hx, y + hy]));
    paint(beak, "Y");
    paint(beak, "y", (x, y) => y >= 8.6 + hy);
    paint(beak, "T", (x) => x >= 26.6 + hx);
    const nx = Math.round(24 + hx), ny = Math.round(6 + hy);
    if (g[ny]?.[nx] === "Y") g[ny][nx] = "y";            // nostril
    // eye
    const ex = Math.round(19 + hx), ey = Math.round(6 + hy);
    if (eye === "open") { g[ey][ex] = "E"; g[ey][ex + 1] = "P"; }
    else { g[ey][ex] = "K"; g[ey][ex + 1] = "K"; }
    // stubby wing: darker edge, lighter top feathers, two feather tips at the back
    if (wing === "rest") {
      paint(ell(12.0, 14.4, 4.7, 3.1), "S");
      paint(ell(12.4, 14.1, 3.9, 2.4), "G");
      paint(ell(12.6, 13.4, 3.0, 1.2), "H");
      paint(rect(7, 15, 9, 16), "S"); paint(rect(6, 16, 8, 17), "S");
    } else {
      const up = poly([[7.2, 12.2], [8.2, 7.4], [11.6, 5.2], [15.4, 7.2], [15.0, 11.4], [11.0, 13.0]]);
      paint(up, "S");
      paint(poly([[8.4, 11.6], [9.2, 7.8], [11.8, 6.4], [14.4, 7.9], [14.0, 10.8], [11.0, 12.0]]), "G");
      paint(poly([[9.6, 8.2], [11.8, 6.8], [13.8, 8.2], [11.6, 8.8]]), "H");
    }
    // 1-px outline around everything
    const out = g.map((r) => r.slice());
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      if (g[y][x] !== ".") continue;
      const n = [[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dy]) => g[y + dy]?.[x + dx] && g[y + dy][x + dx] !== ".");
      if (n) out[y][x] = "K";
    }
    return out;
  }

  function toPaths(grid, ox, oy) {
    const byColor = {};
    grid.forEach((row, y) => row.forEach((c, x) => {
      if (c === ".") return;
      (byColor[c] ||= []).push(`M${x + ox} ${y + oy}h1v1h-1z`);
    }));
    return Object.entries(byColor).map(([c, d]) => `<path fill="${PAL[c]}" d="${d.join("")}"/>`).join("");
  }

  const FRAMES = {
    idle: raster(),
    blink: raster({ eye: "closed" }),
    flap: raster({ wing: "up" }),
    peck: raster({ hx: 2, hy: 3 }),
    look: raster({ hy: -1 }),
  };

  const QUIPS = [
    "Auditing VPC subnets…", "Herding legacy containers…", "Reconciling dependency cycles…",
    "Checking every wave against the 3 TB limit…", "Right-sizing an m5.large, politely.",
    "Validating, then validating the validation.", "Counting servers. Then counting them again.",
    "Moving the CRM early, as requested.", "No undersized instances on my watch.",
    "Extinct since 1681. Migrating since 2026.", "Peck. Plan. Validate. Repeat.",
  ];
  const NODE_QUIPS = {
    discover: "Reading the inventory…", build_graph: "Tracing dependencies through the graph…",
    size_and_price: "Pricing AWS instances…", assess_risk: "Scoring end-of-life OS risk…",
    plan_waves: "Packing waves under the limit…", validate: "Checking every rule…",
    repair: "The Repair Agent is resizing servers…", reprice: "Re-pricing after repairs…",
    draft_review: "Drafting notes for your review…", human_review: "Waiting on your decisions.",
    explain: "Writing and fact-checking wave notes…", finalize: "Exporting the plan…",
  };

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { /* storage blocked */ } },
  };

  function mount(host) {
    if (!host || host.dataset.dodo) return;
    host.dataset.dodo = "1";
    const frames = Object.entries(FRAMES)
      .map(([k, g]) => `<g class="dodo-frame" data-frame="${k}"${k === "idle" ? "" : " hidden"}>${toPaths(g, 0, DODO_Y)}</g>`).join("");
    host.innerHTML = `
      <div class="dodo-bubble" aria-hidden="true"><span class="dodo-text"></span></div>
      <button class="dodo-btn" type="button" aria-label="Dodo, the planner mascot. Activate for a status line.">
        <svg class="dodo-svg" viewBox="0 0 ${STAGE_W} ${STAGE_H}" width="${STAGE_W * 3}" height="${STAGE_H * 3}"
          shape-rendering="crispEdges" aria-hidden="true" focusable="false">
          <g class="dodo-cloud">${toPaths(pixelCloud(), 35, 1)}</g>
          <g class="dodo-blocks"></g>
          <g class="dodo-body">${frames}</g>
        </svg>
      </button>
      <button class="dodo-hide" type="button" aria-label="Hide the Dodo" title="Hide the Dodo">×</button>`;
    const btn = host.querySelector(".dodo-btn"), bubble = host.querySelector(".dodo-bubble");
    const text = host.querySelector(".dodo-text"), body = host.querySelector(".dodo-body");
    const blocks = host.querySelector(".dodo-blocks");
    let frameT, quipT, busyT, idleT, qi = Math.floor(Math.random() * QUIPS.length), busy = false, lastQuip = 0;

    const show = (name) => host.querySelectorAll(".dodo-frame").forEach((f) => (f.hidden = f.dataset.frame !== name));
    const flash = (name, ms) => { show(name); clearTimeout(frameT); frameT = setTimeout(() => show("idle"), ms); };
    const say = (msg, ms = 3400) => {
      text.textContent = msg; bubble.classList.add("on"); lastQuip = Date.now();
      clearTimeout(quipT);
      if (ms) quipT = setTimeout(() => bubble.classList.remove("on"), ms);
    };
    const hop = () => {
      if (reduced.matches) return;
      body.classList.remove("hop"); void body.getBBox(); body.classList.add("hop");
      let n = 0;
      const flapper = setInterval(() => { show(n % 2 ? "idle" : "flap"); if (++n > 4) { clearInterval(flapper); show("idle"); } }, 90);
    };

    // cloud blocks: pecked blocks float up into the little cloud (servers "migrating")
    const BLOCK_C = ["#77bd80", "#3987e5", "#94a3b8"];
    let bi = 0;
    function spawnBlock() {
      if (blocks.childElementCount >= 2) return;
      const c = BLOCK_C[bi++ % BLOCK_C.length], y = 17 + (bi % 2) * 3;
      const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.setAttribute("class", "dodo-block");
      g.innerHTML = `<rect x="31" y="${y}" width="3" height="3" fill="${c}"/><rect x="31" y="${y}" width="3" height="1" fill="#ffffff" opacity=".35"/>`;
      blocks.appendChild(g);
    }
    function peck() {
      if (reduced.matches) return;
      flash("peck", 220);
      const b = blocks.firstElementChild;
      if (b) setTimeout(() => { b.classList.add("up"); setTimeout(() => b.remove(), 900); }, 160);
      setTimeout(spawnBlock, 700);
    }

    function idleLoop() {
      clearTimeout(idleT);
      idleT = setTimeout(() => {
        if (!busy && !reduced.matches) { Math.random() < 0.7 ? flash("blink", 140) : flash("look", 900); }
        idleLoop();
      }, 2600 + Math.random() * 3400);
    }
    function setBusy(on) {
      if (on === busy) return;
      busy = on;
      host.classList.toggle("busy", on);
      clearInterval(busyT);
      if (on) { spawnBlock(); busyT = setInterval(peck, 1500); }
      else { blocks.innerHTML = ""; show("idle"); }
    }

    btn.addEventListener("click", () => { hop(); say(QUIPS[qi++ % QUIPS.length]); });
    btn.addEventListener("pointerenter", () => { if (!busy) show("look"); if (Date.now() - lastQuip > 6000 && !busy) say("Click me for a status line.", 2200); });
    btn.addEventListener("pointerleave", () => { if (!busy) show("idle"); });
    host.querySelector(".dodo-hide").addEventListener("click", () => {
      host.closest("[data-dodo-home]")?.classList.add("dodo-off"); store.set("clomap.dodo", "off");
      document.dispatchEvent(new CustomEvent("clomap:dodo", { detail: { on: false } }));
    });

    document.addEventListener("clomap:activity", (e) => {
      const { state, node, text: t } = e.detail || {};
      if (state === "busy") {
        setBusy(true);
        const msg = t || NODE_QUIPS[node];
        if (msg && Date.now() - lastQuip > 1800) say(msg, 0);
      } else if (state === "idle") {
        setBusy(false); bubble.classList.remove("on");
      } else if (state === "review") {
        setBusy(false); say(NODE_QUIPS.human_review, 5000);
      } else if (state === "done") {
        setBusy(false); hop(); setTimeout(hop, 520); say(t || "Plan validated. Waves are go.", 4200);
      } else if (state === "error") {
        setBusy(false); say(t || "That one failed. The audit trail has the details.", 5200);
      }
    });
    idleLoop();
  }

  function pixelCloud() {
    const rows = [
      "....KKKK....",
      "..KKWWWWK...",
      ".KWWWWWWWKK.",
      "KWWWWWWWWWWK",
      "KWWWWWWWWWWK",
      ".KKKKKKKKKK.",
    ];
    return rows.map((r) => r.split(""));
  }

  window.CloMapDodo = { mount, frames: FRAMES, palette: PAL, toPaths, size: { W, H } };
})();
