# Draws the dark theme's original silk line-wave art, and turns screenshots into grayscale crops.
# Art is generated once into a cache folder; delete the folder to regenerate it.
import argparse
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageOps

ART = {  # file name -> (width, height, silk() options)
    "silk-cover.png": (2400, 2160, dict(lines=120, seed=0.3, cy=0.5, amp=0.27, fade=0.38)),
    "silk-band.png": (3000, 900, dict(lines=90, seed=1.4, cy=0.6, amp=0.28, twist=0.8)),
    "silk-arch.png": (1400, 1600, dict(lines=80, seed=2.2, cy=0.55, amp=0.26, twist=1.2)),
    "silk-close.png": (1600, 1800, dict(lines=90, seed=4.0, cy=0.5, amp=0.24, bg=(26, 26, 28))),
}


def silk(w, h, lines=90, seed=0.0, cy=0.55, amp=0.22, twist=1.0, bg=(11, 11, 12), fade=0.0, ss=2):
    # A twisted ribbon of thin white lines; ss supersamples for smooth curves.
    # fade hides that fraction of the left edge so the art melts into a black slide.
    W, H = w * ss, h * ss
    layer = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(layer)
    for i in range(lines):
        t = i / (lines - 1)
        ph = seed + twist * (t - 0.5) * 2.6
        pts = []
        for k in range(241):
            u = k / 240
            env = math.sin(math.pi * min(1, u * 1.05))
            wave = math.sin(2.1 * math.pi * u + ph) * (0.55 + 0.45 * math.cos(1.3 * math.pi * u - ph * 0.6))
            y = (cy + amp * wave + (t - 0.5) * 0.16 * (0.4 + env)) * H
            pts.append((-0.05 * W + u * 1.1 * W, y))
        d.line(pts, fill=int(40 + 150 * (1 - abs(t - 0.5) * 2) ** 1.5), width=ss)
    soft = layer.filter(ImageFilter.GaussianBlur(10 * ss)).point(lambda v: min(255, v * 2) // 3)
    layer = Image.composite(Image.new("L", (W, H), 255), layer, soft)
    if fade:
        mask = Image.new("L", (W, H), 255)
        ramp = Image.linear_gradient("L").rotate(90, expand=True)  # 0 at left, 255 at right
        mask.paste(ramp.resize((int(W * fade), H)), (0, 0))
        layer = Image.composite(layer, Image.new("L", (W, H), 0), mask)
    img = Image.composite(Image.new("RGB", (W, H), (245, 245, 245)), Image.new("RGB", (W, H), bg), layer)
    return img.resize((w, h), Image.LANCZOS)


def ensure_art(folder):
    os.makedirs(folder, exist_ok=True)
    for name, (w, h, opts) in ART.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            silk(w, h, **opts).save(path)
    return folder


def gray_crop(src, out, box=None):
    # Grayscale (optionally cropped) product screenshot, so it sits calmly in a monochrome deck.
    im = Image.open(src).convert("RGB")
    if box:
        im = im.crop(box)
    ImageOps.grayscale(im).convert("RGB").save(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Make dark-theme art or a grayscale screenshot crop.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("art", help="generate the silk art into a folder")
    a.add_argument("folder")
    g = sub.add_parser("gray", help="grayscale and crop a screenshot")
    g.add_argument("src")
    g.add_argument("out")
    g.add_argument("--box", type=int, nargs=4, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    args = ap.parse_args()
    if args.cmd == "art":
        print("art in", ensure_art(args.folder))
    else:
        gray_crop(args.src, args.out, args.box)
        print("wrote", args.out)
