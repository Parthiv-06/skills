"""Build the readiness report page from readiness.json (the gates' verdict) and page.json (your words).
Refuses to build unless every failed gate has a fix and every silent wrong answer is explained."""
USAGE = """Usage:
  python3 build_readiness_page.py readiness.json page.json OUT.html

page.json:
  title, summary                      strings; the summary says the verdict and the one reason that matters most
  agent: {what}                       what the agent does, in one sentence
  failures: {case_id: why}            for every SILENT-WRONG or LOUD-WRONG case: the root cause, with file:line
  fixes: [{gates: [G2, ...], fix, effort: S|M|L, unlocks}]   every failed gate appears in at least one fix
  notes: ["..."]                      optional"""
import html
import json
import os
import re
import sys

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "readiness-template.html")


def main():
    a = sys.argv[1:]
    if len(a) != 3 or a[0] in ("-h", "--help"):
        sys.exit(USAGE)
    r, page = json.load(open(a[0])), json.load(open(a[1]))
    errs = []
    for k in ("title", "summary"):
        if not str(page.get(k, "")).strip():
            errs.append(f"{k}: required")
    if not (page.get("agent") or {}).get("what"):
        errs.append("agent.what: required")
    covered = {g for f in page.get("fixes", []) for g in f.get("gates", [])}
    for g in r["gates"]:
        if g["status"] == "fail" and g["id"] not in covered:
            errs.append(f"fixes: nothing fixes {g['id']} {g['name']}")
    for f in page.get("fixes", []):
        if not (f.get("fix") and f.get("effort") in ("S", "M", "L") and f.get("unlocks")):
            errs.append(f"fixes: each needs fix, effort S/M/L, and unlocks ({f.get('fix', '?')[:40]})")
    for c in r["cases"]:
        if c["status"] in ("SILENT-WRONG", "LOUD-WRONG", "CRASH"):
            why = (page.get("failures") or {}).get(c["id"], "")
            if not why:
                errs.append(f"failures.{c['id']}: say why it failed")
            elif not re.search(r"[\w./\-]+:\d+", why):
                errs.append(f"failures.{c['id']}: point to the cause with file:line")
    if errs:
        sys.exit("page.json is incomplete:\n  " + "\n  ".join(errs))
    data = dict(r, title=page["title"], summary=page["summary"], agent=page["agent"], fixes=page.get("fixes", []),
                failures=page.get("failures", {}), notes=page.get("notes", []))
    out = open(TEMPLATE).read().replace("{{TITLE}}", html.escape(page["title"]))
    out = out.replace("{{DATA}}", json.dumps(data, indent=1, ensure_ascii=False).replace("</", "<\\/"))
    open(a[2], "w").write(out)
    print(f"Wrote {a[2]}: verdict {r['verdict']}, {len(r['gates'])} gates, {len(page.get('fixes', []))} fixes")


if __name__ == "__main__":
    main()
