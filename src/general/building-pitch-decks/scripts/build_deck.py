# Builds a 14-slide customer deck (.pptx) from deck.json in the light or dark template.
# Validates the content first and refuses to build on errors; text-fit problems print as WARN.
import argparse
import json
import os
import sys

from lxml import etree
from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_art  # noqa: E402

ROLES = ["cover", "problem", "cost", "statement", "flow", "inside", "before_after", "proof", "roi",
         "compare", "trust", "stack", "rollout", "closing"]
REQUIRED = {
    "cover": ["tagline", "promise"],
    "problem": ["number", "numberLabel", "source", "heading", "aside", "leaks"],
    "cost": ["title", "stats", "approaches", "footnote"],
    "statement": ["big", "line"],
    "flow": ["title", "nodes", "caption"],
    "inside": ["title", "items"],
    "before_after": ["title", "before", "after"],
    "proof": ["title", "stats"],
    "roi": ["title", "stats", "assumptions"],
    "compare": ["title", "columns", "us", "rows"],
    "trust": ["title", "items"],
    "stack": ["title", "items"],
    "rollout": ["title", "steps"],
    "closing": ["headline", "sub", "cta"],
}
COUNTS = {("problem", "leaks"): (3, 3), ("cost", "stats"): (2, 2), ("cost", "approaches"): (3, 3),
          ("flow", "nodes"): (5, 5), ("inside", "items"): (3, 4), ("proof", "stats"): (3, 3),
          ("roi", "stats"): (3, 3), ("compare", "columns"): (3, 4), ("trust", "items"): (4, 4),
          ("stack", "items"): (3, 3), ("rollout", "steps"): (4, 4)}


def validate(spec, base):
    errs = [f"top-level '{k}' is missing" for k in ("project", "date") if not spec.get(k)]
    roles = [s.get("role") for s in spec.get("slides", [])]
    if roles != ROLES:
        errs.append(f"slides must be exactly these roles in order: {', '.join(ROLES)}; got {roles}")
    for s in spec.get("slides", []):
        r = s.get("role")
        for f in REQUIRED.get(r, []):
            if s.get(f) in (None, "", []):
                errs.append(f"{r}: '{f}' is missing")
        for (role, f), (lo, hi) in COUNTS.items():
            if r == role and isinstance(s.get(f), list) and not lo <= len(s[f]) <= hi:
                errs.append(f"{r}: '{f}' needs {lo}-{hi} items, has {len(s[f])}")
        for t in ("title", "heading"):
            if t in s and not (isinstance(s[t], list) and len(s[t]) == 2):
                errs.append(f"{r}: '{t}' must be [loud part, quiet part]")
        if r in ("problem", "cost", "roi") and not (s.get("sources") or s.get("source")):
            errs.append(f"{r}: every number here needs 'sources' (or label it an estimate in notes)")
        if s.get("image"):
            s["image"] = os.path.join(base, s["image"]) if not os.path.isabs(s["image"]) else s["image"]
            if not os.path.exists(s["image"]):
                errs.append(f"{r}: image not found: {s['image']}")
        if r == "compare" and isinstance(s.get("columns"), list):
            if not 0 <= s.get("us", -1) < len(s["columns"]):
                errs.append("compare: 'us' must index our column in 'columns'")
            for row in s.get("rows", []):
                if len(row.get("values", [])) != len(s["columns"]):
                    errs.append(f"compare: row '{row.get('label')}' needs one value per column")
    return errs


def finish_package(prs):
    # python-pptx omits notesMasterIdLst; PowerPoint tolerates it but Keynote rejects the file.
    # Also drops the stale 4:3 size label so importers trust the 16:9 dimensions.
    pres = prs.part._element
    pres.find(qn("p:sldSz")).attrib.pop("type", None)
    rid = next((r.rId for r in prs.part.rels.values() if r.reltype == RT.NOTES_MASTER), None)
    if rid and pres.find(qn("p:notesMasterIdLst")) is None:
        lst = etree.Element(qn("p:notesMasterIdLst"))
        etree.SubElement(lst, qn("p:notesMasterId")).set(qn("r:id"), rid)
        pres.find(qn("p:sldMasterIdLst")).addnext(lst)


def build(spec, out, template, art_dir):
    theme = __import__(f"theme_{template}")
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    if template == "dark":
        make_art.ensure_art(art_dir)
    slides = theme.render(prs, spec, art_dir)
    for s, d in zip(slides, spec["slides"]):
        notes = d.get("notes", "")
        if d.get("sources"):
            notes += "\n\nSources:\n" + "\n".join(f"- {x}" for x in d["sources"])
        s.notes_slide.notes_text_frame.text = notes
    prs.core_properties.title = spec["project"]
    finish_package(prs)
    prs.save(out)
    return theme.problems


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build a customer deck from deck.json.")
    ap.add_argument("deck")
    ap.add_argument("out", help="output .pptx path")
    ap.add_argument("--template", choices=["light", "dark"], required=True)
    ap.add_argument("--art", default=os.path.expanduser("~/.cache/building-pitch-decks/art"),
                    help="folder for the dark theme's generated art (made once, then reused)")
    a = ap.parse_args()
    spec = json.load(open(a.deck))
    errors = validate(spec, os.path.dirname(os.path.abspath(a.deck)))
    if errors:
        print("deck.json has problems; nothing was built:")
        print("\n".join(f"  - {e}" for e in errors))
        sys.exit(2)
    warnings = build(spec, a.out, a.template, a.art)
    for w in warnings:
        print("WARN", w)
    print(f"built {a.out} ({a.template}, {len(spec['slides'])} slides)")
