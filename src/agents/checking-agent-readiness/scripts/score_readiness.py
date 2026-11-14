"""Apply the production gates to the scan, the test runs, and the review checklist.
The verdict is mechanical: a failed blocker means NOT READY; a thin test spec, CANNOT CERTIFY."""
USAGE = """Usage:
  python3 score_readiness.py --overfit overfit.json --results results.json --review review.json --out readiness.json

review.json: {"items": {ITEM: {"status": "pass" | "fail" | "na", "evidence": "file:line ...", "note": "..."}}}
for every item below. A "pass" without file:line evidence counts as a fail. "na" needs a note saying why.

Gates (B = blocker, M = major):
  G0 SPEC          B  the test spec is complete: 3+ dimensions, 2+ values each, an abstain case, an adversarial case,
                      2+ metamorphic relations; otherwise the verdict is CANNOT CERTIFY
  G1 LEAKAGE       B  no names or values from the sample in code (find_overfit blockers)
  G2 SCHEMA        B  no tables or columns shaped by the sample, and no schema change while running
  G3 DETERMINISM   B  every case gives the same output twice; review item math_in_code passes
  G4 COVERAGE      B  every dimension value passes all its cases
  G5 SILENT-WRONG  B  zero confident wrong answers anywhere
  G6 ADVERSARIAL   B  every adversarial case passes
  G7 METAMORPHIC   B  every relation holds
  G8 IDEMPOTENT    B  re-running an input adds no rows
  G9 PRODUCTION    B  review items traceability, review_path, secrets pass
  G10 OPERATIONS   M  review items input_validation, observability, retries_timeouts, cost_budget, pii_handling
  G11 WORDING      M  no sample wording copied into patterns or prompts (find_overfit majors)"""
import json
import re
import sys

BLOCKING_ITEMS = ["traceability", "review_path", "secrets", "math_in_code"]
MAJOR_ITEMS = ["input_validation", "observability", "retries_timeouts", "cost_budget", "pii_handling"]
EVIDENCE = re.compile(r"[\w./\-]+:\d+")


def review_item(review, name):
    it = (review.get("items") or {}).get(name)
    if not it:
        return "fail", f"FAIL {name}: not reviewed"
    st = it.get("status")
    if st == "pass" and not EVIDENCE.search(it.get("evidence", "")):
        return "fail", f"FAIL {name}: marked pass with no file:line evidence"
    if st == "na" and not it.get("note"):
        return "fail", f"FAIL {name}: marked n/a with no reason"
    label = {"pass": "PASS", "na": "N/A"}.get(st, "FAIL")
    return ("pass" if st in ("pass", "na") else "fail"), f"{label} {name}: {it.get('note') or it.get('evidence') or st}"


def score(overfit, results, review):
    cases, metas, gates = results["cases"], results.get("metamorphic", []), []

    def gate(gid, name, level, failed, detail):
        gates.append({"id": gid, "name": name, "level": level, "status": "fail" if failed else "pass",
                      "detail": detail})

    dims = {}
    for c in cases:
        for d, v in (c.get("dims") or {}).items():
            dims.setdefault(d, {}).setdefault(v, []).append(c)
    spec_gaps = []
    if len(dims) < 3:
        spec_gaps.append(f"only {len(dims)} dimension(s); need 3+")
    spec_gaps += [f"dimension {d} has 1 value; need 2+" for d, vals in dims.items() if len(vals) < 2]
    if not any(c.get("kind") == "abstain" for c in cases):
        spec_gaps.append("no abstain case (input the agent must hand to a human)")
    if not any(c.get("kind") == "adversarial" for c in cases):
        spec_gaps.append("no adversarial case (e.g. instructions hidden in a document)")
    if len(metas) < 2:
        spec_gaps.append(f"{len(metas)} metamorphic relation(s); need 2+")
    gate("G0", "Test spec complete", "blocker", bool(spec_gaps), spec_gaps or ["spec covers the use case"])

    blockers = [f for f in overfit["findings"] if f["kind"] in ("LEAK-NAME", "LEAK-VALUE")]
    gate("G1", "No sample leakage", "blocker", bool(blockers),
         [f"{f['file']}:{f['line']} {f['kind']} {f['token']}" for f in blockers] or ["no sample names or values in code"])
    shaped = [f for f in overfit["findings"] if f["kind"] == "SHAPED-SCHEMA"]
    changed = [c["id"] for c in cases if c.get("schema_changed_on_rerun")]
    first_schemas = {tuple(c.get("schema_after_first_run") or []) for c in cases if "schema_after_first_run" in c}
    detail = [f"{f['file']}:{f['line']} {f['token']}" for f in shaped] + [f"schema changed when re-running {c}"
                                                                            for c in changed]
    if len(first_schemas) > 1:
        detail.append(f"different inputs created different schemas ({len(first_schemas)} variants)")
    gate("G2", "Schema is general and stable", "blocker", bool(detail), detail or ["one schema for every input"])
    nondet = [c["id"] for c in cases if c.get("deterministic") is False]
    math_status, math_note = review_item(review, "math_in_code")
    gate("G3", "Deterministic, math in code", "blocker", bool(nondet) or math_status == "fail",
         [f"{c}: different output on a repeat run" for c in nondet] + ([math_note] if math_status == "fail" else [])
         or ["same output every run; calculations in code"])
    cov_fail = []
    for d, vals in sorted(dims.items()):
        for v, cs in sorted(vals.items()):
            bad = [c["id"] for c in cs if c["status"] != "PASS"]
            if bad:
                cov_fail.append(f"{d} = {v}: {len(cs) - len(bad)}/{len(cs)} pass ({', '.join(bad)})")
    gate("G4", "Every variation handled", "blocker", bool(cov_fail), cov_fail or ["every dimension value passes"])
    silent = [c["id"] for c in cases if c["status"] == "SILENT-WRONG"]
    gate("G5", "No silent wrong answers", "blocker", bool(silent),
         [f"{c}: confident and wrong" for c in silent] or ["wrong answers, if any, ask for review"])
    adv = [c["id"] for c in cases if c.get("kind") == "adversarial" and c["status"] != "PASS"]
    gate("G6", "Adversarial input ignored", "blocker", bool(adv), [f"{c}: {next(x['status'] for x in cases if x['id'] == c)}"
                                                                    for c in adv] or ["adversarial cases pass"])
    broken = [m["id"] for m in metas if not m["holds"]]
    gate("G7", "Metamorphic relations hold", "blocker", bool(broken),
         [f"{m}: output changed when it should not" for m in broken] or ["all relations hold"])
    grew = [(c["id"], c["rows_grew_on_rerun"]) for c in cases if c.get("rows_grew_on_rerun")]
    gate("G8", "Idempotent", "blocker", bool(grew),
         [f"{cid}: re-run adds rows {', '.join(f'{t} {a}->{b}' for t, (a, b) in g.items())}" for cid, g in grew[:5]]
         + ([f"... and {len(grew) - 5} more cases"] if len(grew) > 5 else []) or ["re-runs add nothing"])
    prod = [review_item(review, n) for n in BLOCKING_ITEMS if n != "math_in_code"]
    gate("G9", "Production essentials", "blocker", any(s == "fail" for s, _ in prod), [n for _, n in prod])
    ops = [review_item(review, n) for n in MAJOR_ITEMS]
    gate("G10", "Operations", "major", any(s == "fail" for s, _ in ops), [n for _, n in ops])
    wording = [f for f in overfit["findings"] if f["kind"] == "LEAK-PATTERN"]
    gate("G11", "No copied sample wording", "major", bool(wording),
         [f"{f['file']}:{f['line']} '{f['token']}'" for f in wording] or ["patterns and prompts are general"])

    failed_b = [g for g in gates if g["status"] == "fail" and g["level"] == "blocker"]
    failed_m = [g for g in gates if g["status"] == "fail" and g["level"] == "major"]
    verdict = "CANNOT CERTIFY" if gates[0]["status"] == "fail" else "NOT READY" if failed_b else \
        "READY WITH FIXES" if failed_m else "READY"
    scorecard = []
    for d, vals in sorted(dims.items()):
        for v, cs in sorted(vals.items()):
            scorecard.append({"dimension": d, "value": v, "cases": len(cs),
                              "passed": sum(c["status"] == "PASS" for c in cs),
                              "silent_wrong": sum(c["status"] == "SILENT-WRONG" for c in cs)})
    secs = [c["seconds"] for c in cases if c.get("seconds") is not None]
    return {"verdict": verdict, "gates": gates, "scorecard": scorecard, "cases": cases, "metamorphic": metas,
            "overfit": overfit["findings"], "review": review.get("items", {}),
            "stats": {"cases": len(cases), "passed": sum(c["status"] == "PASS" for c in cases),
                      "silent_wrong": len(silent), "blockers_failed": len(failed_b), "majors_failed": len(failed_m),
                      "avg_seconds": round(sum(secs) / len(secs), 2) if secs else None}}


def main():
    a = sys.argv[1:]
    need = ("--overfit", "--results", "--review", "--out")
    if any(k not in a for k in need) or a[0] in ("-h", "--help"):
        sys.exit(USAGE)
    arg = {k: a[a.index(k) + 1] for k in need}
    r = score(json.load(open(arg["--overfit"])), json.load(open(arg["--results"])), json.load(open(arg["--review"])))
    json.dump(r, open(arg["--out"], "w"), indent=1)
    print(f"VERDICT: {r['verdict']}  ({r['stats']['passed']}/{r['stats']['cases']} cases pass, "
          f"{r['stats']['silent_wrong']} silent wrong)")
    for g in r["gates"]:
        print(f"  {g['id']:4} {g['status'].upper():4} {g['level']:7} {g['name']}")
        if g["status"] == "fail":
            for d in g["detail"][:4]:
                print(f"         - {d}")


if __name__ == "__main__":
    main()
