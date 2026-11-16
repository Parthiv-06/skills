# Light theme: white Apple-style slides, numbered sections, footer, gradient headline numbers.
# render() takes the shared deck spec; adapt() maps each slide role onto one of these layouts.
import json
import sys

from lxml import etree
from PIL import ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

W, H = 13.333, 7.5
M = 0.8
CW = W - 2 * M
FG, FG2, FG3, LINE = "1D1D1F", "6E6E73", "86868B", "D2D2D7"
TILE, FLAME, ACCENT, WHITE = "F5F5F7", "BF4800", "0071E3", "FFFFFF"
GRAD = [(0, "0090F7"), (38000, "BA62FC"), (72000, "F2416B"), (100000, "F55600")]
FONT = "Helvetica Neue"
TTC = "/System/Library/Fonts/HelveticaNeue.ttc"  # macOS; measure() falls back without it
problems = []  # text-fit warnings collected while building


def measure(text, size, bold):
    # Width in inches of one line of text, used to size gradient boxes and check fit.
    try:
        font = ImageFont.truetype(TTC, int(size * 10), index=1 if bold else 0)
    except OSError:
        return len(text) * size * (0.58 if bold else 0.52) / 72
    return font.getlength(text) / 10 / 72


def fits(paras, w, h, line):
    # Greedy word wrap with the real font metrics; warns when text needs more height than the box.
    total = 0
    for runs, size, bold in paras:
        words, lines, cur = "".join(t for t, _ in runs).replace("\n", " \n ").split(" "), 1, ""
        for word in filter(None, words):
            if word == "\n":
                lines, cur = lines + 1, ""
                continue
            trial = (cur + " " + word).strip()
            if measure(trial, size, bold) > w and cur:
                lines, cur = lines + 1, word
            else:
                cur = trial
        total += lines * size * line / 72
    if total > h + 0.02:
        problems.append(f"overflow {total:.2f}in > {h:.2f}in: {''.join(t for t, _ in paras[0][0])[:50]!r}")


def grad_fill_xml(tag="gradFill", ang=0):
    g = etree.SubElement(etree.Element("x"), qn(f"a:{tag}"), rotWithShape="1")
    lst = etree.SubElement(g, qn("a:gsLst"))
    for pos, col in GRAD:
        gs = etree.SubElement(lst, qn("a:gs"), pos=str(pos))
        etree.SubElement(gs, qn("a:srgbClr"), val=col)
    etree.SubElement(g, qn("a:lin"), ang=str(ang), scaled="1")
    return g


def style_run(run, size, color, bold, spc):
    f = run.font
    f.size, f.bold, f.name = Pt(size), bold, FONT
    rpr = run._r.get_or_add_rPr()
    if spc is not None:
        rpr.set("spc", str(int(spc)))
    if color == "grad":
        rpr.insert(0, grad_fill_xml())
    else:
        f.color.rgb = RGBColor.from_string(color)


def text(slide, x, y, w, h, paras, align="l", anchor="t", line=1.15, spc_em=-0.01, check=True):
    """paras: list of (runs, size, bold); runs: list of (text, color). Color may be 'grad'."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap, tf.auto_size = True, MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    for i, (runs, size, bold) in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
        p.line_spacing = line
        if i:
            p.space_before = Pt(size * 0.45)
        for t, color in runs:
            for k, part in enumerate(t.split("\n")):
                if k:
                    p.add_line_break()
                r = p.add_run()
                r.text = part
                style_run(r, size, color, bold, spc_em * size * 100)
    if check:
        fits(paras, w, h, line * 1.2)
    return box


def plain(slide, x, y, w, h, s, size, color=FG, bold=False, **kw):
    return text(slide, x, y, w, h, [([(s, color)], size, bold)], **kw)


def shape(slide, kind, x, y, w, h, fill=TILE, radius=0.2, grad=False):
    sp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    style = sp._element.find(qn("p:style"))
    if style is not None:
        sp._element.remove(style)  # drop theme shadows and outlines
    sp.line.fill.background()
    if grad:
        sppr = sp._element.spPr
        for old in sppr.findall(qn("a:solidFill")):
            sppr.remove(old)
        sppr.insert(list(sppr).index(sppr.find(qn("a:prstGeom"))) + 1, grad_fill_xml(ang=0))
    else:
        sp.fill.solid()
        sp.fill.fore_color.rgb = RGBColor.from_string(fill)
    if kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        sp.adjustments[0] = min(0.5, radius / min(w, h))
    return sp



CT, CB = 2.2, 6.45  # content area between the title block and the footnote line
DECK = {}  # deck-wide fields (project, total slides) for footers


def card(slide, x, y, w, h, fill=TILE):
    return shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill)


def grad_border(slide, x, y, w, h, inner=WHITE, t=0.035):
    # Template's highlighted card: gradient ring around a solid card.
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, grad=True, radius=0.22)
    shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x + t, y + t, w - 2 * t, h - 2 * t, inner, radius=0.22 - t)


def hairline(slide, x, y, w, color=LINE, weight=0.75):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x), Inches(y), Inches(x + w), Inches(y))
    style = c._element.find(qn("p:style"))
    if style is not None:
        c._element.remove(style)  # its effectRef draws a shadow in Keynote
    c.line.color.rgb, c.line.width = RGBColor.from_string(color), Pt(weight)
    return c


def arrow(slide, x1, y, x2):
    c = hairline(slide, x1, y, x2 - x1, FG, 1.25)
    etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"), type="triangle", w="med", len="med")


def gradient_number(slide, x, y, s, size, align="l", h=None):
    # Box hugs the text so the full blue-to-orange sweep shows on the number itself.
    w = measure(s, size, True) * 1.04 + 0.1
    if align == "c":
        x = (W - w) / 2
    text(slide, x, y, w, h or size / 72 * 1.25, [([(s, "grad")], size, True)], line=0.95, spc_em=-0.04, check=False)
    return w


def centered(height):
    # Top y that centers a block of this height in the content area.
    return CT + max(0, (CB - CT - height) / 2)


def header(slide, d, n):
    text(slide, M, 0.6, CW, 0.3, [([(f"{n:02d}   ", FG3), (d["eyebrow"], FLAME)], 13, True)], spc_em=0.01)
    loud, quiet = d["title"]
    text(slide, M, 0.95, CW, 0.75, [([(loud + " ", FG), (quiet, FG3)], 36, True)], line=0.98, spc_em=-0.035)


def footnote(slide, s):
    if s:
        plain(slide, M, 6.56, CW, 0.28, s, 9, FG3, spc_em=0)


def footer(slide, n):
    hairline(slide, M, 6.92, CW)
    left = DECK["project"] + ("   ·   Confidential" if DECK.get("confidential") else "")
    plain(slide, M, 7.0, 6, 0.25, left, 9, FG3, spc_em=0.01)
    plain(slide, W - M - 1.5, 7.0, 1.5, 0.25, f"{n:02d} / {DECK['total']:02d}", 9, FG3, align="r", spc_em=0.01)


def card_text(slide, x, y, w, h, i, c, title=19, body=15):
    lead = f"{i + 1:02d}" + (f"   {c['kicker']}" if c.get("kicker") else "")
    paras = [([(lead, FLAME if c.get("kicker") else FG3)], 11, True),
             ([(c["title"], FG)], title, True), ([(c["body"], FG2)], body, False)]
    text(slide, x + 0.34, y + 0.32, w - 0.68, h - 0.55, paras, line=1.12)


def hero(s, d, n):
    plain(s, M, 1.95, CW, 0.4, d["eyebrow"], 16, FLAME, True, align="c", spc_em=0)
    plain(s, M, 2.4, CW, 1.45, d["name"], 88, FG, True, align="c", line=0.95, spc_em=-0.045)
    plain(s, 2.2, 3.95, W - 4.4, 0.95, d["lede"], 24, FG2, align="c", line=1.12, spc_em=-0.02)
    w = 1.1
    shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, (W - w) / 2, 5.15, w, 0.06, grad=True, radius=0.03)
    hairline(s, M, 6.55, CW)
    plain(s, M, 6.7, 4.5, 0.3, "Prepared for  " + d["preparedFor"], 11, FG2, spc_em=0.01)
    plain(s, (W - 3) / 2, 6.7, 3, 0.3, d["date"], 11, FG2, align="c", spc_em=0.01)
    plain(s, W - M - 3, 6.7, 3, 0.3, "Confidential" if DECK.get("confidential") else "", 11, FG2, align="r", spc_em=0.01)


def problem(s, d, n):
    header(s, d, n)
    gradient_number(s, M - 0.05, 2.3, d["number"], 96)
    plain(s, M, 3.88, 5.2, 0.4, d["numberLabel"], 15, FG2)
    plain(s, 6.9, 2.55, W - M - 6.9, 1.5, d["aside"], 20, FG, True, line=1.15, spc_em=-0.02)
    k, gap, y, h = len(d["cards"]), 0.28, 4.45, 1.95
    cw = (CW - gap * (k - 1)) / k
    for i, c in enumerate(d["cards"]):
        x = M + i * (cw + gap)
        card(s, x, y, cw, h)
        card_text(s, x, y, cw, h, i, c, title=18, body=14)
    footnote(s, d.get("footnote"))


def cost(s, d, n):
    header(s, d, n)
    for i, st in enumerate(d["stats"]):
        y = 2.35 + i * 2.0
        if i == 0:
            gradient_number(s, M - 0.04, y, st["number"], 72)
        else:
            plain(s, M - 0.03, y, 4.5, 1.25, st["number"], 72, FG, True, line=0.95, spc_em=-0.04, check=False)
        plain(s, M, y + 1.28, 4.6, 0.6, st["label"], 14, FG2)
    rx, rw = 6.3, W - M - 6.3
    plain(s, rx, 2.4, rw, 0.3, d["approachesLabel"].upper(), 11, FG3, True, spc_em=0.04)
    for i, a in enumerate(d["approaches"]):
        y = 2.8 + i * 1.22
        hairline(s, rx, y, rw)
        text(s, rx, y + 0.2, rw, 0.95, [([(a["name"], FG)], 18, True), ([(a["gap"], FG2)], 14, False)], line=1.1)
    footnote(s, d.get("footnote"))


def statement(s, d, n):
    plain(s, M, 2.3, CW, 0.4, d["eyebrow"], 16, FLAME, True, align="c", spc_em=0)
    gradient_number(s, 0, 2.78, d["big"], 64, align="c")
    plain(s, 1.9, 4.05, W - 3.8, 1.3, d["line"], 30, FG, True, align="c", line=1.08, spc_em=-0.025)


def diagram(s, d, n):
    header(s, d, n)
    nodes, gap, h = d["nodes"], 0.5, 1.95
    y = centered(0.45 + h + 0.45 + 0.7) + 0.45
    k = len(nodes)
    bw = (CW - gap * (k - 1)) / k
    for i, nd in enumerate(nodes):
        x = M + i * (bw + gap)
        if i:
            plain(s, x, y - 0.42, bw, 0.3, f"STEP {i}", 11, FLAME, True, spc_em=0.04)
        else:
            plain(s, x, y - 0.42, bw, 0.3, "INPUT", 11, FG3, True, spc_em=0.04)
        card(s, x, y, bw, h, TILE if i else WHITE)
        if i == 0:
            b = s.shapes[-1]
            b.line.color.rgb, b.line.width = RGBColor.from_string(FG), Pt(1.25)
        text(s, x + 0.18, y, bw - 0.36, h, [([(nd["label"], FG)], 19, True), ([(nd["sub"], FG2)], 13.5, False)],
             align="c", anchor="m", line=1.08)
        if i < k - 1:
            arrow(s, x + bw + 0.08, y + h / 2, x + bw + gap - 0.08)
    plain(s, 2.0, y + h + 0.45, W - 4.0, 0.7, d["caption"], 16, FG2, align="c", line=1.2)


def cards(s, d, n):
    header(s, d, n)
    items, gap = d["cards"], 0.28
    k = len(items)
    rows = 1 if k <= 4 else 2
    per = k if rows == 1 else (k + 1) // 2
    cw = (CW - gap * (per - 1)) / per
    ch = 2.8 if rows == 1 else 1.95
    top = centered(rows * ch + (rows - 1) * gap)
    for i, c in enumerate(items):
        r, j = divmod(i, per)
        x, y = M + j * (cw + gap), top + r * (ch + gap)
        card(s, x, y, cw, ch)
        card_text(s, x, y, cw, ch, i, c, title=20 if per <= 3 else 19, body=15 if per <= 3 else 14)
    footnote(s, d.get("footnote"))


def before_after(s, d, n):
    header(s, d, n)
    gap, h = 0.3, 3.95
    y = centered(h)
    tw = (CW - gap) / 2
    for i, key in enumerate(["before", "after"]):
        t, x = d[key], M + i * (tw + gap)
        if key == "after":
            grad_border(s, x, y, tw, h)
        else:
            card(s, x, y, tw, h)
        px = x + 0.45
        plain(s, px, y + 0.4, tw - 0.9, 0.3, t["label"].upper(), 11, FG3, True, spc_em=0.04)
        plain(s, px, y + 0.74, tw - 0.9, 0.9, t["number"], 50, FG, True, line=0.95, spc_em=-0.04)
        plain(s, px, y + 1.52, tw - 0.9, 0.35, t["unit"], 14, FG2)
        hairline(s, px, y + 2.02, tw - 0.9)
        text(s, px, y + 2.2, tw - 0.9, 1.6, [([(b, FG)], 16, False) for b in t["points"]], line=1.12)
    footnote(s, d.get("footnote"))


def stats(s, d, n):
    header(s, d, n)
    items, gap = d["stats"], 0.35
    k = len(items)
    cw = (CW - gap * (k - 1)) / k
    y = centered(3.0 + (0.8 if d.get("assumptions") else 0))
    for i, st in enumerate(items):
        x = M + i * (cw + gap)
        hairline(s, x, y, cw, FG, 1.0)
        gradient_number(s, x - 0.04, y + 0.3, st["number"], 64)
        plain(s, x, y + 1.5, cw, 0.75, st["label"], 18, FG, True, line=1.1)
        plain(s, x, y + 2.15, cw, 0.85, st["how"], 13, FG2, line=1.18)
    if d.get("assumptions"):
        card(s, M, y + 3.15, CW, 0.72)
        plain(s, M + 0.3, y + 3.15, CW - 0.6, 0.72, d["assumptions"], 11, FG2, anchor="m", line=1.2)
    footnote(s, d.get("footnote"))


def table(s, d, n):
    header(s, d, n)
    cols, rows = d["columns"], d["rows"]
    lw = 4.5
    cw = (CW - lw) / len(cols)
    rh = 0.78
    top = centered(0.62 + rh * len(rows))
    us = d["us"]
    ux = M + lw + us * cw
    grad_border(s, ux + 0.06, top - 0.18, cw - 0.12, 0.62 + rh * len(rows) + 0.3, t=0.03)
    for j, c in enumerate(cols):
        plain(s, M + lw + j * cw, top, cw, 0.4, c, 13, FG if j == us else FG2, True, align="c", spc_em=0)
    for i, r in enumerate(rows):
        y = top + 0.62 + i * rh
        hairline(s, M, y, lw + us * cw - 0.1)
        plain(s, M, y, lw - 0.2, rh, r["label"], 16, FG, True, anchor="m", line=1.08)
        for j, v in enumerate(r["values"]):
            cx = M + lw + j * cw
            if v == "✓":
                dot = 0.17
                shape(s, MSO_SHAPE.OVAL, cx + (cw - dot) / 2, y + (rh - dot) / 2, dot, dot, FG, grad=j == us)
            else:
                color, size = (FG3, 18) if v == "—" else (FG2, 13)
                plain(s, cx, y, cw, rh, v, size, color, align="c", anchor="m", spc_em=0)
    footnote(s, d.get("footnote"))


def timeline(s, d, n):
    header(s, d, n)
    steps = d["steps"]
    k = len(steps)
    y = centered(3.1) + 0.3
    cw = CW / k
    hairline(s, M, y, CW)
    for i, st in enumerate(steps):
        x, dot = M + i * cw, 0.2
        shape(s, MSO_SHAPE.OVAL, x, y - dot / 2, dot, dot, FG, grad=i == 0)
        plain(s, x, y + 0.45, cw - 0.4, 0.3, st["when"].upper(), 11, FLAME, True, spc_em=0.04)
        plain(s, x, y + 0.82, cw - 0.4, 0.95, st["title"], 21, FG, True, line=1.05, spc_em=-0.025)
        plain(s, x, y + 1.85, cw - 0.4, 1.2, st["body"], 14, FG2, line=1.18)
    footnote(s, d.get("footnote"))


def closing(s, d, n):
    plain(s, M, 1.95, CW, 0.4, d["eyebrow"], 16, FLAME, True, align="c", spc_em=0)
    plain(s, 1.6, 2.4, W - 3.2, 1.9, d["headline"], 54, FG, True, align="c", line=0.98, spc_em=-0.04)
    plain(s, 2.2, 4.45, W - 4.4, 0.5, d["sub"], 22, FG2, align="c", line=1.15)
    pw, ph = measure(d["cta"], 17, True) + 0.9, 0.62
    pill = shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, (W - pw) / 2, 5.3, pw, ph, ACCENT, radius=ph / 2)
    tf = pill.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = d["cta"]
    style_run(r, 17, WHITE, True, 0)
    hairline(s, M, 6.55, CW)
    plain(s, M, 6.7, CW, 0.3, d["contact"], 11, FG2, align="c", spc_em=0.01)


LAYOUTS = {"hero": hero, "problem": problem, "cost": cost, "statement": statement, "diagram": diagram,
           "cards": cards, "before-after": before_after, "stats": stats, "table": table,
           "timeline": timeline, "closing": closing}
NO_FOOTER = {"hero", "statement", "closing"}



EYEBROWS = {"problem": "The problem", "cost": "What it costs today", "statement": "Where we come in",
            "flow": "How it works", "inside": "What's inside", "before_after": "One real case",
            "proof": "Proof", "roi": "Your return", "compare": "Compared", "trust": "Trust and safety",
            "stack": "Fits your stack", "rollout": "Rollout", "closing": "Next step"}
MARKS = {"yes": "✓", "no": "—"}


def adapt(spec):
    # Maps each shared slide role to a light layout dict; the shared schema is in deck-json.md.
    out = []
    for d in spec["slides"]:
        r = d["role"]
        e = d.get("eyebrow", EYEBROWS.get(r, ""))
        base = {"eyebrow": e, "title": d.get("title"), "footnote": d.get("footnote")}
        if r == "cover":
            s = {"layout": "hero", "eyebrow": spec.get("for", ""), "name": spec["project"] + ".",
                 "lede": d["promise"], "preparedFor": spec.get("preparedFor", "[Customer name]"),
                 "date": spec["date"]}
        elif r == "problem":
            s = {**base, "layout": "problem", "title": d["heading"], "number": d["number"],
                 "numberLabel": d["numberLabel"], "aside": d["aside"], "cards": d["leaks"],
                 "footnote": d.get("source")}
        elif r == "cost":
            s = {**base, "layout": "cost", "stats": d["stats"], "approaches": d["approaches"],
                 "approachesLabel": d.get("approachesLabel", "How it's handled today")}
        elif r == "statement":
            s = {"layout": "statement", "eyebrow": e, "big": d["big"], "line": d["line"]}
        elif r == "flow":
            s = {**base, "layout": "diagram", "nodes": d["nodes"], "caption": d["caption"]}
        elif r in ("inside", "trust"):
            s = {**base, "layout": "cards", "cards": d["items"]}
        elif r == "stack":
            s = {**base, "layout": "cards",
                 "cards": [{"title": x["label"], "body": x["body"]} for x in d["items"]]}
        elif r == "before_after":
            s = {**base, "layout": "before-after", "before": d["before"], "after": d["after"]}
        elif r == "proof":
            s = {**base, "layout": "stats", "stats": d["stats"]}
        elif r == "roi":
            s = {**base, "layout": "stats", "stats": d["stats"], "assumptions": d["assumptions"]}
        elif r == "compare":
            rows = [{"label": x["label"], "values": [MARKS.get(v, v) for v in x["values"]]}
                    for x in d["rows"]]
            s = {**base, "layout": "table", "columns": d["columns"], "us": d["us"], "rows": rows}
        elif r == "rollout":
            s = {**base, "layout": "timeline", "steps": d["steps"]}
        else:
            s = {"layout": "closing", "eyebrow": e, "headline": d["headline"], "sub": d["sub"],
                 "cta": d["cta"], "contact": "   ·   ".join(spec.get("contact", []))}
        out.append(s)
    return out


def render(prs, spec, art_dir=None):
    global FONT
    FONT = spec.get("font", FONT)
    slides = adapt(spec)
    DECK.update(project=spec["project"], confidential=spec.get("confidential", True),
                total=len(slides))
    made = []
    for i, d in enumerate(slides, 1):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = RGBColor.from_string(WHITE)
        LAYOUTS[d["layout"]](s, d, i)
        if d["layout"] not in NO_FOOTER:
            footer(s, i)
        made.append(s)
    return made
