"""Build the web app's image assets from the originals in public/.

    python scripts/build_web_assets.py

* logo marks with transparent backgrounds, recovered from public/logo.png (flat mint background):
  each pixel is un-mixed against the background along the line to its nearest ink (black stroke or green
  fill), which keeps the anti-aliased edges clean. Two variants: original ink (light theme) and reversed
  strokes (dark theme). Plus favicons.
* team photos cropped to one 4:5 portrait size with the face at the same height: web/static/team-1..4.jpg
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "public"
OUT = ROOT / "web" / "static"
ASSETS = OUT / "assets"

GREEN = (119, 189, 128)        # sampled from the logo
INK = (6, 8, 7)
REVERSED_STROKE = (231, 236, 243)   # --text in the dark theme
REVERSED_GREEN = (134, 205, 143)    # a touch lighter so it holds up on #0B0F17


def unmix(im: Image.Image, box: tuple[int, int, int, int]) -> tuple[Image.Image, Image.Image]:
    """Return (light-theme RGBA, dark-theme RGBA) versions of the logo region with a transparent background."""
    src = im.crop(box).convert("RGB")
    bg = im.getpixel((5, 5))
    w, h = src.size
    light = Image.new("RGBA", (w, h))
    dark = Image.new("RGBA", (w, h))
    sp, lp, dp = src.load(), light.load(), dark.load()

    def project(p, ink):
        d = [ink[i] - bg[i] for i in range(3)]
        v = [p[i] - bg[i] for i in range(3)]
        dd = sum(x * x for x in d)
        t = max(0.0, min(1.0, sum(v[i] * d[i] for i in range(3)) / dd))
        resid = sum((v[i] - t * d[i]) ** 2 for i in range(3))
        return t, resid

    for y in range(h):
        for x in range(w):
            p = sp[x, y]
            tk, rk = project(p, INK)
            tg, rg = project(p, GREEN)
            if rg < rk and tg > 0.15:
                a = tg
                lp[x, y] = (*GREEN, int(a * 255))
                dp[x, y] = (*REVERSED_GREEN, int(a * 255))
            else:
                a = tk if tk > 0.06 else 0.0
                lp[x, y] = (*INK, int(a * 255))
                dp[x, y] = (*REVERSED_STROKE, int(a * 255))
    return light, dark


def mark_box(im: Image.Image) -> tuple[int, int, int, int]:
    """Bounding box of the cloud mark (everything above the wordmark)."""
    bg = im.getpixel((5, 5))
    px = im.load()
    rows = []
    for y in range(0, 570):
        if any(sum(abs(px[x, y][i] - bg[i]) for i in range(3)) > 90 for x in range(0, im.width, 2)):
            rows.append(y)
    # the mark is the first contiguous block of inked rows
    top = rows[0]
    bottom = top
    for y in rows[1:]:
        if y - bottom > 12:
            break
        bottom = y
    cols = [x for x in range(im.width)
            if any(sum(abs(px[x, y][i] - bg[i]) for i in range(3)) > 90 for y in range(top, bottom + 1, 2))]
    pad = 8
    return max(0, cols[0] - pad), max(0, top - pad), min(im.width, cols[-1] + pad + 1), bottom + pad + 1


def fit(im: Image.Image, height: int) -> Image.Image:
    return im.resize((round(im.width * height / im.height), height), Image.LANCZOS)


def crop_portrait(path: Path, face_x: float, face_y: float, crop_h: float) -> Image.Image:
    """4:5 crop of height crop_h (fraction of the image height) with the face at 40% from the top."""
    im = Image.open(path).convert("RGB")
    W, H = im.size
    ch = min(H, round(crop_h * H))
    cw = min(W, round(ch * 4 / 5))
    ch = round(cw * 5 / 4)
    cx, cy = face_x * W, face_y * H
    left = int(min(max(0, cx - cw / 2), W - cw))
    top = int(min(max(0, cy - 0.40 * ch), H - ch))
    return im.crop((left, top, left + cw, top + ch)).resize((520, 650), Image.LANCZOS)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    logo = Image.open(SRC / "logo.png").convert("RGB")
    box = mark_box(logo)
    light, dark = unmix(logo, box)
    fit(light, 192).save(ASSETS / "clomap-mark.png", optimize=True)
    fit(dark, 192).save(ASSETS / "clomap-mark-reversed.png", optimize=True)
    print("mark box", box, "->", fit(light, 192).size)

    # favicons: the mark on the app's dark canvas (touch icons cannot be transparent)
    canvas = Image.new("RGBA", (512, 512), (11, 15, 23, 255))
    m = fit(dark, 300)
    canvas.alpha_composite(m, ((512 - m.width) // 2, (512 - m.height) // 2))
    canvas.convert("RGB").resize((180, 180), Image.LANCZOS).save(ASSETS / "apple-touch-icon.png", optimize=True)
    canvas.save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    canvas.resize((64, 64), Image.LANCZOS).save(ASSETS / "favicon-64.png", optimize=True)

    team = [("Chaitanya.jpeg", .50, .33, .80), ("Dhruvik.png", .48, .42, 1.0),
            ("Tejas.jpeg", .50, .38, .74), ("Vraj.jpeg", .46, .40, 1.0)]
    for i, (name, fx, fy, chh) in enumerate(team, 1):
        crop_portrait(SRC / name, fx, fy, chh).save(OUT / f"team-{i}.jpg", quality=84, optimize=True, progressive=True)
        print(f"team-{i}.jpg <- {name}")


if __name__ == "__main__":
    main()
