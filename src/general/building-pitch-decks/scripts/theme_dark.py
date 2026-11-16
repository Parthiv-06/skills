# Dark theme ("Mono"): black cover and closing, light content slides, white/black cards, silk art.
# render() takes the shared deck spec; art PNGs come from make_art.ensure_art() in IMG.
import json
import sys

from lxml import etree
from PIL import Image, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

W, H, M = 13.333, 7.5, 0.8
CW = W - 2 * M
INK, CANVAS, CARD = "0B0B0C", "F3F3F3", "FFFFFF"
T1, T2, T3, LINE = "111111", "5A5A5A", "8A8A8A", "DADADA"
ON1, ON2 = "FFFFFF", "A8A8A8"
TTC = "/System/Library/Fonts/Avenir Next.ttc"
WEIGHTS = {"regular": ("Avenir Next", False, 7), "medium": ("Avenir Next Medium", False, 5),
           "demi": ("Avenir Next Demi Bold", False, 2), "bold": ("Avenir Next", True, 0)}
IMG = "art"  # set by render() to the generated art folder
DECK, problems = {}, []


def measure(s, size, weight):
    # Width in inches of one line; approximates when Avenir Next is missing (non-macOS).
    try:
        f = ImageFont.truetype(TTC, int(size * 10), index=WEIGHTS[weight][2])
    except OSError:
        return len(s) * size * 0.56 / 72
    return f.getlength(s) / 720


def fits(paras, w, h):
    # Greedy wrap with real Avenir metrics; records a warning when text needs more height than its box.
    total = 0
    for idx, (s, size, weight, _, line) in enumerate(paras):
        lines = 0
        for part in s.split("\n"):
            lines, cur = lines + 1, ""
            for word in part.split():
                trial = (cur + " " + word).strip()
                if measure(trial, size, weight) > w and cur:
                    lines, cur = lines + 1, word
                else:
                    cur = trial
        total += lines * size * line * 1.2 / 72 + (size * 0.4 / 72 if idx else 0)
    if total > h + 0.05:
        problems.append(f"overflow {total:.2f}>{h:.2f}in: {paras[0][0][:45]!r}")


def text(slide, x, y, w, h, paras, align="l", anchor="t", check=True):
    """paras: list of (text, size, weight, color, line_spacing); '\\n' makes a soft line break."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap, tf.auto_size = True, MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    for i, (s, size, weight, color, line) in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
        p.line_spacing = line
        if i:
            p.space_before = Pt(size * 0.4)
        for k, part in enumerate(s.split("\n")):
            if k:
                p.add_line_break()
            r = p.add_run()
            r.text = part
            name, bold, _ = WEIGHTS[weight]
            r.font.name, r.font.bold, r.font.size = name, bold, Pt(size)
            r.font.color.rgb = RGBColor.from_string(color)
            if size >= 28:
                r._r.get_or_add_rPr().set("spc", str(int(-0.02 * size * 100)))
    if check:
        fits(paras, w, h)
    return box


def one(slide, x, y, w, h, s, size, weight="regular", color=T1, line=1.1, **kw):
    return text(slide, x, y, w, h, [(s, size, weight, color, line)], **kw)


def shadow(sp, blur=18, dist=3, alpha=8):
    eff = etree.SubElement(sp._element.spPr, qn("a:effectLst"))
    sh = etree.SubElement(eff, qn("a:outerShdw"), blurRad=str(int(blur * 12700)), dist=str(int(dist * 12700)),
                          dir="5400000", algn="t", rotWithShape="0")
    clr = etree.SubElement(sh, qn("a:srgbClr"), val="000000")
    etree.SubElement(clr, qn("a:alpha"), val=str(alpha * 1000))


def grad_v(sp, top, bottom):
    sppr = sp._element.spPr
    for old in sppr.findall(qn("a:solidFill")):
        sppr.remove(old)
    g = etree.Element(qn("a:gradFill"), rotWithShape="1")
    lst = etree.SubElement(g, qn("a:gsLst"))
    for pos, col in ((0, top), (100000, bottom)):
        etree.SubElement(etree.SubElement(lst, qn("a:gs"), pos=str(pos)), qn("a:srgbClr"), val=col)
    etree.SubElement(g, qn("a:lin"), ang="5400000", scaled="1")
    sppr.insert(list(sppr).index(sppr.find(qn("a:prstGeom"))) + 1, g)


def box(slide, x, y, w, h, fill=CARD, radius=0.16, kind=MSO_SHAPE.ROUNDED_RECTANGLE, shade=False, line=None):
    sp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    style = sp._element.find(qn("p:style"))
    if style is not None:
        sp._element.remove(style)
    sp.fill.solid()
    sp.fill.fore_color.rgb = RGBColor.from_string(fill)
    if line:
        sp.line.color.rgb, sp.line.width = RGBColor.from_string(line), Pt(1)
    else:
        sp.line.fill.background()
    if kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        sp.adjustments[0] = min(0.5, radius / min(w, h))
    if shade:
        shadow(sp)
    return sp


def circle(slide, cx, cy, d, fill, label="", color=ON1, size=12, shade=False):
    sp = box(slide, cx - d / 2, cy - d / 2, d, d, fill, kind=MSO_SHAPE.OVAL, shade=shade)
    if label:
        one(slide, cx - d / 2, cy - d / 2, d, d, label, size, "demi", color, align="c", anchor="m", check=False)
    return sp


def conn(slide, x1, y1, x2, y2, color, weight):
    # Plain line; drops python-pptx's theme style, whose effectRef adds a shadow in Keynote.
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    style = c._element.find(qn("p:style"))
    if style is not None:
        c._element.remove(style)
    c.line.color.rgb, c.line.width = RGBColor.from_string(color), Pt(weight)
    return c


def hline(slide, x, y, w, color=LINE, weight=0.75):
    return conn(slide, x, y, x + w, y, color, weight)


def vline(slide, x, y, h, color=LINE, weight=0.75):
    return conn(slide, x, y, x, y + h, color, weight)


def picture(slide, path, x, y, w, h, radius=0.16, arch=False):
    # Crops the image to fill the frame (like CSS object-fit: cover), then rounds the frame.
    iw, ih = Image.open(path).size
    pic = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    want, have = w / h, iw / ih
    if have > want:
        cut = (1 - want / have) / 2
        pic.crop_left = pic.crop_right = cut
    else:
        cut = (1 - have / want) / 2
        pic.crop_top = pic.crop_bottom = cut
    if radius or arch:
        pic.auto_shape_type = MSO_SHAPE.ROUND_2_SAME_RECTANGLE if arch else MSO_SHAPE.ROUNDED_RECTANGLE
        geom = pic._element.spPr.find(qn("a:prstGeom"))
        av = geom.find(qn("a:avLst"))
        if av is None:
            av = etree.SubElement(geom, qn("a:avLst"))
        val = 50000 if arch else int(min(50000, radius / min(w, h) * 100000))
        etree.SubElement(av, qn("a:gd"), name="adj1" if arch else "adj", fmla=f"val {val}")
    return pic


def background(slide, color):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = RGBColor.from_string(color)


def mark(slide, dark=False):
    # Brand mark: initials in a circle plus the project name, top-left on every slide.
    fill, fg, name = (ON1, INK, ON1) if dark else (INK, ON1, T1)
    circle(slide, M + 0.17, 0.62, 0.34, fill, DECK["initials"], fg, 8.5)
    one(slide, M + 0.46, 0.45, 4, 0.34, DECK["project"], 10.5, "demi", name, anchor="m", check=False)


def title(slide, d, y=1.05):
    loud, quiet = d["title"]
    text(slide, M, y, CW, 0.62, [(loud + " ", 30, "demi", T1, 1.0)], check=False)
    tb = slide.shapes[-1].text_frame.paragraphs[0]
    r = tb.add_run()
    r.text = quiet
    r.font.name, r.font.size, r.font.color.rgb = WEIGHTS["demi"][0], Pt(30), RGBColor.from_string(T3)
    r._r.get_or_add_rPr().set("spc", "-60")
    if d.get("subtitle"):
        one(slide, M, y + 0.62, CW, 0.35, d["subtitle"], 14, "regular", T2)


def page(slide, n):
    one(slide, W - M - 1, 6.95, 1, 0.25, f"{n:02d}", 9, "medium", T3, align="r", check=False)


def footnote(slide, s, dark=False):
    if s:
        one(slide, M, 6.95, CW - 1.5, 0.25, s, 8.5, "regular", T3 if not dark else "6A6A6A", check=False)


def cover(s, d, n):
    background(s, INK)
    picture(s, f"{IMG}/silk-cover.png", 5.0, 0, W - 5.0, H, radius=0)
    mark(s, dark=True)
    one(s, M, 2.45, 7.2, 1.3, d["name"], 74, "bold", ON1, line=0.95)
    one(s, M, 3.85, 6, 0.45, d["tagline"], 18, "demi", ON1)
    one(s, M, 4.38, 5.0, 0.8, d["promise"], 14, "regular", ON2, line=1.25)
    hline(s, M, 6.55, 4.6, "2A2A2A")
    one(s, M, 6.7, 6, 0.3, d["meta"], 10, "medium", "8A8A8A", check=False)


def problem(s, d, n):
    background(s, CANVAS)
    mark(s)
    box(s, M, 1.3, 6.3, 5.35, "E6E6E6", radius=0.2)
    one(s, M + 0.5, 1.8, 5, 0.3, d["panelLabel"].upper(), 10.5, "medium", "6A6A6A")
    one(s, M + 0.45, 2.15, 5.6, 1.45, d["number"], 96, "bold", T1, line=0.95, check=False)
    one(s, M + 0.5, 3.75, 4.3, 0.75, d["numberLabel"], 15, "regular", T2, line=1.2)
    one(s, M + 0.5, 6.05, 4.6, 0.3, d["source"], 8.5, "regular", T3, check=False)
    bx, by, bw, bh = 6.35, 1.6, W - M - 6.35, 4.85
    box(s, bx, by, bw, bh, INK, shade=True)
    px, pw = bx + 0.5, bw - 1.0
    one(s, px, by + 0.45, pw, 0.3, d["eyebrow"].upper(), 10.5, "medium", ON2)
    one(s, px, by + 0.78, pw, 0.95, d["heading"], 22, "demi", ON1, line=1.05)
    one(s, px, by + 1.72, pw, 0.7, d["aside"], 12.5, "regular", ON2, line=1.25)
    for i, c in enumerate(d["leaks"]):
        y = by + 2.6 + i * 0.68
        hline(s, px, y, pw, "2E2E2E")
        one(s, px, y + 0.12, 0.5, 0.3, f"{i + 1:02d}", 11, "demi", ON2, check=False)
        text(s, px + 0.5, y + 0.1, pw - 0.5, 0.55, [(c["title"], 12.5, "demi", ON1, 1.05), (c["body"], 11, "regular", ON2, 1.1)])


def cost(s, d, n):
    background(s, CANVAS)
    mark(s)
    title(s, d)
    tw, th, y0 = 3.7, 2.0, 2.3
    for i, st in enumerate(d["stats"]):
        y = y0 + i * (th + 0.25)
        box(s, M, y, tw, th, INK, shade=True)
        one(s, M + 0.4, y + 0.3, tw - 0.8, 0.85, st["number"], 46, "bold", ON1, line=0.95, check=False)
        one(s, M + 0.4, y + 1.12, tw - 0.8, 0.75, st["label"], 11.5, "regular", ON2, line=1.2)
    rx = M + tw + 0.35
    one(s, rx, y0, 6, 0.3, d["approachesLabel"].upper(), 10.5, "medium", T3)
    k, gap = len(d["approaches"]), 0.25
    cw = (W - M - rx - gap * (k - 1)) / k
    for i, a in enumerate(d["approaches"]):
        x, y, h = rx + i * (cw + gap), y0 + 0.4, 3.85
        box(s, x, y, cw, h, shade=True)
        one(s, x + 0.35, y + 0.35, 1, 0.3, f"{i + 1:02d}", 11, "demi", T3, check=False)
        one(s, x + 0.35, y + 0.7, cw - 0.7, 0.8, a["name"], 16, "demi", T1, line=1.05)
        hline(s, x + 0.35, y + 2.0, cw - 0.7)
        one(s, x + 0.35, y + 2.15, cw - 0.7, 0.3, "WHY IT FALLS SHORT", 9, "medium", T3, check=False)
        one(s, x + 0.35, y + 2.45, cw - 0.7, 1.2, a["gap"], 12, "regular", T2, line=1.25)
    footnote(s, d.get("footnote"))


def statement(s, d, n):
    background(s, INK)
    picture(s, f"{IMG}/silk-band.png", 0, 4.55, W, H - 4.55, radius=0)
    mark(s, dark=True)
    one(s, M, 1.85, CW, 0.35, d["eyebrow"].upper(), 12, "medium", "8A8A8A", align="c")
    one(s, M, 2.25, CW, 1.15, d["big"], 60, "bold", ON1, align="c", line=0.95)
    one(s, 2.0, 3.45, W - 4.0, 0.9, d["line"], 20, "regular", ON2, align="c", line=1.2)


def flow(s, d, n):
    background(s, CANVAS)
    mark(s)
    title(s, d)
    nodes = d["nodes"]
    k, ly = len(nodes), 4.2
    x0, x1 = M + 1.0, W - M - 1.0
    hline(s, M + 0.2, ly, CW - 0.4, "CFCFCF", 1.25)
    for i, nd in enumerate(nodes):
        cx = x0 + i * (x1 - x0) / (k - 1)
        if i == 0:
            circle(s, cx, ly, 0.95, INK, "IN", ON1, 13)
        else:
            circle(s, cx, ly, 0.95, CARD, str(i), T1, 20, shade=True)
        above = i % 2 == 0
        lw = 2.4
        if above:
            vline(s, cx, ly - 0.75, 0.22, "BDBDBD")
            text(s, cx - lw / 2, 2.35, lw, 1.15, [(nd["label"], 16, "demi", T1, 1.0), (nd["sub"], 11.5, "regular", T2, 1.15)],
                 align="c", anchor="b")
        else:
            vline(s, cx, ly + 0.53, 0.22, "BDBDBD")
            text(s, cx - lw / 2, 4.95, lw, 1.15, [(nd["label"], 16, "demi", T1, 1.0), (nd["sub"], 11.5, "regular", T2, 1.15)],
                 align="c")
    one(s, 2.2, 6.35, W - 4.4, 0.45, d["caption"], 12.5, "regular", T2, align="c", line=1.2)


def inside(s, d, n):
    background(s, CANVAS)
    mark(s)
    title(s, d)
    fx, fy, fw, fh = M, 2.3, 6.7, 4.25
    box(s, fx, fy, fw, fh, shade=True)
    img = d.get("image") or f"{IMG}/silk-band.png"
    picture(s, img, fx + 0.18, fy + 0.18, fw - 0.36, fh - 0.36, radius=0.1)
    rx, rw = fx + fw + 0.55, W - M - (fx + fw + 0.55)
    for i, c in enumerate(d["items"]):
        y = 2.3 + i * 1.08
        if i:
            hline(s, rx, y - 0.04, rw)
        circle(s, rx + 0.21, y + 0.36, 0.42, INK, f"{i + 1:02d}", ON1, 9.5)
        text(s, rx + 0.65, y + 0.12, rw - 0.65, 0.92, [(c["title"], 15, "demi", T1, 1.0), (c["body"], 11.5, "regular", T2, 1.2)])
    footnote(s, d.get("footnote"))


def before_after(s, d, n):
    background(s, CANVAS)
    mark(s)
    title(s, d)
    gap, y, h = 0.55, 2.35, 4.05
    cw = (CW - gap) / 2
    for i, key in enumerate(["before", "after"]):
        t, x = d[key], M + i * (cw + gap)
        dark = key == "after"
        box(s, x, y, cw, h, INK if dark else CARD, shade=True)
        c1, c2, ln = (ON1, ON2, "2E2E2E") if dark else (T1, T2, LINE)
        px, pw = x + 0.5, cw - 1.0
        one(s, px, y + 0.45, pw, 0.3, t["label"].upper(), 10.5, "medium", c2)
        one(s, px, y + 0.8, pw, 0.95, t["number"], 54, "bold", c1, line=0.95, check=False)
        one(s, px, y + 1.72, pw, 0.35, t["unit"], 12.5, "regular", c2)
        hline(s, px, y + 2.2, pw, ln)
        text(s, px, y + 2.4, pw, 1.5, [(p, 13.5, "regular", c1, 1.15) for p in t["points"]])
    cx, cy = M + cw + gap / 2, y + h / 2
    circle(s, cx, cy, 0.7, CARD, shade=True)
    c = conn(s, cx - 0.17, cy, cx + 0.15, cy, T1, 2)
    etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"), type="triangle", w="med", len="med")
    footnote(s, d.get("footnote"))


def proof(s, d, n):
    if not d.get("chart"):
        roi(s, {**d, "assumptions": "", "highlight": -1}, n)
        footnote(s, d.get("footnote"))
        return
    background(s, CANVAS)
    mark(s)
    title(s, d)
    cx, cy, cw, ch = M, 2.3, 7.5, 4.3
    box(s, cx, cy, cw, ch, shade=True)
    ch_ = d["chart"]
    one(s, cx + 0.45, cy + 0.35, cw - 0.9, 0.3, ch_["title"], 13, "demi", T1)
    one(s, cx + 0.45, cy + 0.65, cw - 0.9, 0.3, ch_["subtitle"], 10.5, "regular", T3)
    bars = ch_["bars"]
    base, top = cy + ch - 0.8, cy + 1.35
    vmax = max(b["value"] for b in bars)
    k = len(bars)
    slot = (cw - 0.9) / k
    bw = slot * 0.56
    hline(s, cx + 0.45, base, cw - 0.9, "CFCFCF")
    for i, b in enumerate(bars):
        bh = max(0.04, (base - top - 0.3) * b["value"] / vmax)
        x = cx + 0.45 + i * slot + (slot - bw) / 2
        sp = box(s, x, base - bh, bw, bh, INK, radius=0.05)
        grad_v(sp, "111111", "9A9A9A")
        one(s, x - 0.3, base - bh - 0.3, bw + 0.6, 0.25, f"{b['value']:,}", 10, "demi", T1, align="c", check=False)
        one(s, x - 0.35, base + 0.1, bw + 0.7, 0.5, b["label"], 9.5, "regular", T2, align="c", line=1.05)
    rx, rw = cx + cw + 0.55, W - M - (cx + cw + 0.55)
    for i, st in enumerate(d["stats"]):
        y = 2.3 + i * 1.45
        if i:
            hline(s, rx, y - 0.1, rw)
        one(s, rx, y, rw, 0.7, st["number"], 38, "bold", T1, line=0.95, check=False)
        one(s, rx, y + 0.66, rw, 0.3, st["label"], 13, "demi", T1)
        one(s, rx, y + 0.95, rw, 0.4, st["how"], 10.5, "regular", T3, line=1.15)
    footnote(s, d.get("footnote"))


def roi(s, d, n):
    background(s, CANVAS)
    mark(s)
    title(s, d)
    k, gap, y, h = len(d["stats"]), 0.3, 2.35, 3.3
    cw = (CW - gap * (k - 1)) / k
    for i, st in enumerate(d["stats"]):
        x = M + i * (cw + gap)
        dark = i == d.get("highlight", 1)
        box(s, x, y, cw, h, INK if dark else CARD, shade=True)
        c1, c2 = (ON1, ON2) if dark else (T1, T2)
        one(s, x + 0.45, y + 0.5, cw - 0.9, 1.0, st["number"], 54, "bold", c1, line=0.95, check=False)
        one(s, x + 0.45, y + 1.6, cw - 0.9, 0.6, st["label"], 15, "demi", c1, line=1.1)
        one(s, x + 0.45, y + 2.35, cw - 0.9, 0.7, st["how"], 11.5, "regular", c2, line=1.2)
    if d.get("assumptions"):
        one(s, M, 5.95, CW, 0.6, d["assumptions"], 10.5, "regular", T2, line=1.3)


def compare(s, d, n):
    background(s, CANVAS)
    mark(s)
    title(s, d)
    tx, ty, tw, th = M, 2.3, CW, 4.2
    box(s, tx, ty, tw, th, shade=True)
    cols, rows, us = d["columns"], d["rows"], d["us"]
    lw = 4.6
    colw = (tw - lw - 0.3) / len(cols)
    ux = tx + lw + us * colw
    box(s, ux + 0.05, ty + 0.18, colw - 0.1, th - 0.36, INK, radius=0.14)
    hy = ty + 0.45
    for j, c in enumerate(cols):
        one(s, tx + lw + j * colw, hy, colw, 0.35, c, 11, "demi", ON1 if j == us else T2, align="c", check=False)
    rh = (th - 1.15) / len(rows)
    for i, r in enumerate(rows):
        y = ty + 0.95 + i * rh
        hline(s, tx + 0.45, y, lw - 0.45 + us * colw - 0.05)
        one(s, tx + 0.45, y, lw - 0.6, rh, r["label"], 13.5, "demi", T1, anchor="m", line=1.05)
        for j, v in enumerate(r["values"]):
            x = tx + lw + j * colw
            if v == "yes":
                circle(s, x + colw / 2, y + rh / 2, 0.16, ON1 if j == us else T1)
            else:
                one(s, x, y, colw, rh, "—" if v == "no" else v, 13 if v == "no" else 11, "regular",
                    "6A6A6A" if j == us else T3, align="c", anchor="m", check=False)


def pills(s, d, n):
    background(s, CANVAS)
    mark(s)
    title(s, d)
    items, gap = d["items"], 0.3
    cols = 2
    pw, ph = (CW - gap) / cols, 1.75
    for i, c in enumerate(items):
        r, j = divmod(i, cols)
        x, y = M + j * (pw + gap), 2.4 + r * (ph + gap)
        box(s, x, y, pw, ph, radius=0.32, shade=True)
        circle(s, x + 0.75, y + ph / 2, 0.72, INK, f"{i + 1:02d}", ON1, 12)
        text(s, x + 1.4, y, pw - 1.75, ph, [(c["title"], 16, "demi", T1, 1.0), (c["body"], 12, "regular", T2, 1.2)], anchor="m")


def arch(s, d, n):
    background(s, CANVAS)
    mark(s)
    picture(s, f"{IMG}/silk-arch.png", M, 1.25, 4.6, H - 1.25 - 0.6, arch=True)
    rx, rw = M + 4.6 + 0.8, W - M - (M + 4.6 + 0.8)
    loud, quiet = d["title"]
    text(s, rx, 1.45, rw, 1.3, [(loud + "\n" + quiet, 30, "demi", T1, 1.0)])
    for i, it in enumerate(d["items"]):
        y = 3.05 + i * 1.2
        hline(s, rx, y, rw)
        one(s, rx, y + 0.18, rw, 0.3, it["label"].upper(), 10, "medium", T3)
        one(s, rx, y + 0.45, rw, 0.7, it["body"], 14.5, "regular", T1, line=1.2)


def steps(s, d, n):
    background(s, CANVAS)
    mark(s)
    title(s, d)
    st = d["steps"]
    k, gap, base = len(st), 0.25, 6.55
    cw = (CW - gap * (k - 1)) / k
    for i, t in enumerate(st):
        h = 2.35 + i * 0.5
        x, y = M + i * (cw + gap), base - h
        dark = i == 0
        box(s, x, y, cw, h, INK if dark else CARD, shade=True)
        c1, c2 = (ON1, ON2) if dark else (T1, T2)
        one(s, x + 0.35, y + 0.35, cw - 0.7, 0.3, t["when"].upper(), 10, "medium", c2)
        one(s, x + 0.35, y + 0.68, cw - 0.7, 0.75, t["title"], 16, "demi", c1, line=1.05)
        one(s, x + 0.35, y + 1.45, cw - 0.7, 0.85, t["body"], 11.5, "regular", c2, line=1.2)


def closing(s, d, n):
    background(s, INK)
    picture(s, f"{IMG}/silk-close.png", 7.35, 0.75, W - M - 7.35, H - 1.5, radius=0.2)
    mark(s, dark=True)
    one(s, M, 1.75, 6.3, 1.05, d["big"], 60, "bold", ON1, line=0.95)
    one(s, M, 2.95, 6.2, 0.8, d["headline"], 20, "demi", ON1, line=1.15)
    one(s, M, 3.75, 6.2, 0.4, d["sub"], 13.5, "regular", ON2)
    pw = measure(d["cta"], 13.5, "demi") + 0.8
    pill = box(s, M, 4.4, pw, 0.52, ON1, radius=0.26)
    one(s, M, 4.4, pw, 0.52, d["cta"], 13.5, "demi", INK, align="c", anchor="m", check=False)
    one(s, M, 5.45, 4, 0.3, "CONTACT", 10, "medium", "8A8A8A")
    text(s, M, 5.75, 6, 0.9, [(line, 12.5, "regular", ON1 if i == 0 else ON2, 1.15) for i, line in enumerate(d["contact"])])


LAYOUTS = {"cover": cover, "problem": problem, "cost": cost, "statement": statement, "flow": flow,
           "inside": inside, "before-after": before_after, "proof": proof, "roi": roi, "compare": compare,
           "pills": pills, "arch": arch, "steps": steps, "closing": closing}
DARK = {"cover", "statement", "closing"}



EYEBROWS = {"problem": "The problem", "statement": "Where we come in"}
ROLE_LAYOUT = {"trust": "pills", "stack": "arch", "rollout": "steps", "before_after": "before-after"}


def adapt(spec):
    # Maps each shared slide role to a dark layout dict; the shared schema is in deck-json.md.
    out = []
    for d in spec["slides"]:
        r = d["role"]
        s = {**d, "layout": ROLE_LAYOUT.get(r, r), "eyebrow": d.get("eyebrow", EYEBROWS.get(r, ""))}
        if r == "cover":
            meta = [f"Prepared for {spec.get('preparedFor', '[Customer name]')}", spec["date"]]
            if spec.get("confidential", True):
                meta.append("Confidential")
            s.update(name=spec["project"], meta="   ·   ".join(meta))
        elif r == "problem":
            s.update(heading="\n".join(d["heading"]), panelLabel=d.get("panelLabel", "The scale"))
        elif r == "cost":
            s.setdefault("approachesLabel", "How it's handled today")
        elif r == "closing":
            s.update(big=d.get("big", "Thank you."), contact=spec.get("contact", []))
        out.append(s)
    return out


def render(prs, spec, art_dir):
    global IMG
    IMG = art_dir
    DECK.update(project=spec["project"],
                initials=spec.get("initials") or "".join(w[0] for w in spec["project"].split()[:2]).upper())
    made = []
    for i, d in enumerate(adapt(spec), 1):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        LAYOUTS[d["layout"]](s, d, i)
        if d["layout"] not in DARK:
            page(s, i)
        made.append(s)
    return made
