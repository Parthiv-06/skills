# Fallback check when Keynote is missing: draws an approximate PNG of each slide in a .pptx.
# Approximate only (no pictures, shadows, or letter-spacing); Keynote's export is the real check.
import sys

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.oxml.ns import qn

DPI = 110
TTC = "/System/Library/Fonts/HelveticaNeue.ttc"
GRAD = [(0, (0, 144, 247)), (.38, (186, 98, 252)), (.72, (242, 65, 107)), (1, (245, 86, 0))]


def px(emu):
    return emu / 914400 * DPI


def grad_at(t):
    for (a, ca), (b, cb) in zip(GRAD, GRAD[1:]):
        if t <= b:
            f = (t - a) / (b - a)
            return tuple(int(ca[i] + (cb[i] - ca[i]) * f) for i in range(3))
    return GRAD[-1][1]


def grad_image(w, h):
    img = Image.new("RGB", (max(w, 1), max(h, 1)))
    d = ImageDraw.Draw(img)
    for x in range(w):
        d.line([(x, 0), (x, h)], fill=grad_at(x / max(w - 1, 1)))
    return img


def font(size_pt, bold):
    try:
        return ImageFont.truetype(TTC, max(1, int(size_pt * DPI / 72)), index=1 if bold else 0)
    except OSError:
        return ImageFont.load_default(max(1, int(size_pt * DPI / 72)))


def draw_shape(img, sh):
    x, y, w, h = (int(px(v)) for v in (sh.left, sh.top, sh.width, sh.height))
    el = sh._element
    if el.tag == qn("p:cxnSp"):
        ln = el.find(".//" + qn("a:ln"))
        col = ln.find(".//" + qn("a:srgbClr")).get("val")
        ImageDraw.Draw(img).line([(x, y), (x + w, y + h)], fill="#" + col, width=max(1, int(int(ln.get("w", 9525)) / 12700 * DPI / 72)))
        return
    sppr = el.find(qn("p:spPr"))
    geom = sppr.find(qn("a:prstGeom")) if sppr is not None else None
    if geom is not None and geom.get("prst") in ("roundRect", "ellipse"):
        prst = geom.get("prst")
        r = 0
        if prst == "roundRect":
            av = sppr.find(".//" + qn("a:gd"))
            adj = int(av.get("fmla").split()[1]) / 100000 if av is not None else 0.1667
            r = int(min(w, h) * adj)
        mask = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(mask)
        if prst == "ellipse":
            md.ellipse([0, 0, w - 1, h - 1], fill=255)
        else:
            md.rounded_rectangle([0, 0, w - 1, h - 1], r, fill=255)
        if sppr.find(qn("a:gradFill")) is not None:
            fill = grad_image(w, h)
        else:
            sf = sppr.find(qn("a:solidFill"))
            col = "#" + sf.find(qn("a:srgbClr")).get("val") if sf is not None else "#ffffff"
            fill = Image.new("RGB", (w, h), col)
        img.paste(fill, (x, y), mask)
        ln = sppr.find(qn("a:ln"))
        if ln is not None and ln.find(qn("a:solidFill")) is not None:
            col = "#" + ln.find(".//" + qn("a:srgbClr")).get("val")
            ImageDraw.Draw(img).rounded_rectangle([x, y, x + w, y + h], r, outline=col, width=2)
    if getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip():
        draw_text(img, sh, x, y, w, h)


def draw_text(img, sh, x, y, w, h):
    tf = sh.text_frame
    lines = []  # (runs_on_line, height, align)
    for p in tf.paragraphs:
        runs = [r for r in p.runs if r.text]
        if not runs:
            continue
        size = runs[0].font.size.pt
        ls = (p.line_spacing or 1.0) * 1.2
        before = (p.space_before.pt if p.space_before else 0) * DPI / 72
        words = []
        for r in runs:
            if r._r.getprevious() is not None and r._r.getprevious().tag == qn("a:br"):
                words.append(("\n", None, None))
            rpr = r._r.find(qn("a:rPr"))
            grad = rpr is not None and rpr.find(qn("a:gradFill")) is not None
            col = "#" + str(r.font.color.rgb) if not grad and r.font.color and r.font.color.type else "#000000"
            for wd in r.text.split():
                words.append((wd, font(r.font.size.pt, r.font.bold), "grad" if grad else col))
        cur, curw, first = [], 0, True
        for wd, f, c in words:
            if wd == "\n":
                lines.append((cur, size * DPI / 72 * ls, p.alignment, before if first else 0))
                cur, curw, first = [], 0, False
                continue
            ww = f.getlength(wd + " ")
            if cur and curw + f.getlength(wd) > w:
                lines.append((cur, size * DPI / 72 * ls, p.alignment, before if first else 0))
                cur, curw, first = [], 0, False
            cur.append((wd, f, c))
            curw += ww
        if cur:
            lines.append((cur, size * DPI / 72 * ls, p.alignment, before if first else 0))
    total = sum(lh + b for _, lh, _, b in lines)
    anchor = tf.vertical_anchor
    cy = y + (h - total) / 2 if str(anchor).startswith("MIDDLE") else y
    d = ImageDraw.Draw(img)
    for words, lh, align, before in lines:
        cy += before
        lw = sum(f.getlength(wd + " ") for wd, f, _ in words) - words[-1][1].getlength(" ")
        cx = x + (w - lw) / 2 if align is not None and "CENTER" in str(align) else x + w - lw if align is not None and "RIGHT" in str(align) else x
        startx = cx
        for wd, f, c in words:
            if c == "grad":
                tw = int(f.getlength(wd)) + 2
                th = int(lh) + 4
                m = Image.new("L", (tw, th), 0)
                ImageDraw.Draw(m).text((0, (lh - f.size) / 2), wd, font=f, fill=255)
                g = grad_image(int(lw) + 2, th).crop((int(cx - startx), 0, int(cx - startx) + tw, th))
                img.paste(g, (int(cx), int(cy)), m)
            else:
                d.text((cx, cy + (lh - f.size) / 2), wd, font=f, fill=c)
            cx += f.getlength(wd + " ")
        cy += lh
    if cy > y + h + 2:
        d.rectangle([x, y, x + w, y + h], outline="red", width=2)


def main(path, out_prefix):
    prs = Presentation(path)
    W, H = int(px(prs.slide_width)), int(px(prs.slide_height))
    for i, s in enumerate(prs.slides, 1):
        img = Image.new("RGB", (W, H), "white")
        for sh in s.shapes:
            draw_shape(img, sh)
        img.save(f"{out_prefix}{i:02d}.png")
    print("rendered", len(prs.slides), "slides")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
