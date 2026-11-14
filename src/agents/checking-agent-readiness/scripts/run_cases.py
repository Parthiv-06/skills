"""Run an agent over every test case in the spec and record exactly how each one passes or fails.
Checks answers, repeats, schema changes, and re-run duplicates; will not start without --yes."""
USAGE = """Usage:
  python3 run_cases.py cases.json --out results.json [--yes]

cases.json:
  command      shell template, e.g. "python3 agent.py {contracts} --invoice {invoice} --db {db}"
               {name} is replaced by that input (lists are space-joined, paths quoted); {db} by a fresh
               SQLite path per run unless "db": false
  workdir      folder to run in (default: the folder holding cases.json)
  review_field output field that is true when the agent asks for a human (default "needs_review")
  tolerance    numeric tolerance for comparisons (default 0.01)
  repeat       runs per case to prove the same input gives the same output (default 2)
  ignore       output fields left out of comparisons, e.g. ["evidence"]
  cases        [{id, dims: {dimension: value, ...}, kind: golden|abstain|adversarial, inputs, expect}]
               a case names every dimension value it exercises, so the sample counts as the plain values
  metamorphic  [{id, base: case id, input: name, transform: "reorder_paragraphs" | "double_spaces" |
                 {"replace": {old: new}}, relation: "same"}]

expect is compared as a subset: every key in it must match the output; lists match as sets of objects on
the keys given, numbers within tolerance. Each case is reported PASS, SILENT-WRONG (wrong and did not ask
for review), LOUD-WRONG (wrong but asked for review), CRASH, or TIMEOUT. With a SQLite {db} it also
reports SCHEMA-CHANGED (tables or views created during a case) and NOT-IDEMPOTENT (rows grow on re-run)."""
import json
import os
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import time


def fill(cmd, inputs, db):
    vals = {}
    for k, v in inputs.items():
        vals[k] = " ".join(shlex.quote(x) for x in v) if isinstance(v, list) else shlex.quote(str(v))
    if db:
        vals["db"] = shlex.quote(db)
    return cmd.format(**vals)


def schema(db):
    if not db or not os.path.exists(db):
        return []
    c = sqlite3.connect(db)
    out = sorted(r[0] for r in c.execute("SELECT type || ' ' || name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))
    c.close()
    return out


def rows(db):
    if not db or not os.path.exists(db):
        return {}
    c = sqlite3.connect(db)
    names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    out = {n: c.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}
    c.close()
    return out


def run(spec, inputs, db, timeout=120):
    t = time.time()
    try:
        p = subprocess.run(fill(spec["command"], inputs, db), shell=True, cwd=spec["workdir"], capture_output=True,
                           text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"status": "TIMEOUT", "seconds": timeout}
    secs = round(time.time() - t, 2)
    if p.returncode != 0:
        return {"status": "CRASH", "seconds": secs, "error": (p.stderr.strip().splitlines() or ["exit " + str(p.returncode)])[-1][:300]}
    try:
        return {"status": "OK", "seconds": secs, "output": json.loads(p.stdout.strip().splitlines()[-1])}
    except (json.JSONDecodeError, IndexError):
        return {"status": "CRASH", "seconds": secs, "error": "output is not JSON: " + p.stdout[:200]}


def strip(o, ignore):
    if isinstance(o, dict):
        return {k: strip(v, ignore) for k, v in o.items() if k not in ignore}
    if isinstance(o, list):
        return [strip(v, ignore) for v in o]
    return o


def match(expect, got, tol):
    """True when every key in expect matches got; lists compare as sets of objects on the expected keys."""
    if isinstance(expect, dict):
        return isinstance(got, dict) and all(k in got and match(v, got[k], tol) for k, v in expect.items())
    if isinstance(expect, list):
        if not isinstance(got, list) or len(expect) != len(got):
            return False
        pool = list(got)
        for e in expect:
            hit = next((g for g in pool if match(e, g, tol)), None)
            if hit is None:
                return False
            pool.remove(hit)
        return True
    if isinstance(expect, bool) or expect is None:
        return bool(got) == bool(expect) if isinstance(expect, bool) else got is None
    if isinstance(expect, (int, float)):
        return isinstance(got, (int, float)) and not isinstance(got, bool) and abs(got - expect) <= tol
    return str(expect).strip().lower() == str(got).strip().lower()


def transform(text, how):
    if how == "reorder_paragraphs":
        paras = [p for p in text.split("\n\n") if p.strip()]
        return "\n\n".join(paras[:1] + paras[1:][::-1]) + "\n"
    if how == "double_spaces":
        return text.replace(" ", "  ")
    if isinstance(how, dict) and "replace" in how:
        for old, new in how["replace"].items():
            text = text.replace(old, new)
        return text
    raise ValueError(f"unknown transform {how}")


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help") or "--out" not in a:
        sys.exit(USAGE)
    spec = json.load(open(a[0]))
    spec.setdefault("workdir", os.path.dirname(os.path.abspath(a[0])))
    tol, rf = spec.get("tolerance", 0.01), spec.get("review_field", "needs_review")
    repeat, ignore = spec.get("repeat", 2), set(spec.get("ignore", []))
    use_db = spec.get("db", True) and "{db}" in spec["command"]
    cases, metas = spec["cases"], spec.get("metamorphic", [])
    runs = len(cases) * repeat + len(metas) * 2 + (len(cases) if use_db else 0)
    if "--yes" not in a:
        sys.exit(f"Plan: {len(cases)} cases x {repeat} runs + {len(metas)} metamorphic pairs"
                 f"{' + re-runs for idempotency' if use_db else ''} = {runs} agent runs.\n"
                 "If the agent calls a paid model, multiply by its cost per run. Re-run with --yes to start.")
    tmp = tempfile.mkdtemp(prefix="readiness-")
    results, by_id = [], {}
    for i, c in enumerate(cases):
        outs = []
        r0 = {}
        for k in range(repeat):
            db = os.path.join(tmp, f"{i}-{k}.db") if use_db else None
            res = run(spec, c["inputs"], db)
            if k == 0 and use_db:
                before = schema(db)
                r0 = {"schema_after_first_run": before}
                rows1 = rows(db)
                again = run(spec, c["inputs"], db)
                grown = {t: (rows1.get(t, 0), n) for t, n in rows(db).items() if n > rows1.get(t, 0)}
                r0["schema_changed_on_rerun"] = schema(db) != before
                r0["rows_grew_on_rerun"] = grown
                r0["rerun_status"] = again["status"]
            outs.append(res)
        first = outs[0]
        dims = c.get("dims") or ({c["dimension"]: c["value"]} if c.get("dimension") else {})
        entry = {"id": c["id"], "dims": dims, "kind": c.get("kind", "golden"),
                 "inputs": c["inputs"], "expect": c.get("expect"), "seconds": first.get("seconds"), **r0}
        if first["status"] != "OK":
            entry["status"], entry["error"] = first["status"], first.get("error")
        else:
            got = first["output"]
            entry["output"] = got
            ok = match(strip(c.get("expect", {}), ignore), strip(got, ignore), tol)
            asked = bool(got.get(rf)) if isinstance(got, dict) else False
            entry["status"] = "PASS" if ok else ("LOUD-WRONG" if asked else "SILENT-WRONG")
            same = all(o.get("status") == "OK" and strip(o["output"], ignore) == strip(got, ignore) for o in outs[1:])
            entry["deterministic"] = same
        results.append(entry)
        by_id[c["id"]] = entry
        print(f"{entry['status']:13} {c['id']:24} {', '.join(f'{k}={v}' for k, v in dims.items())}"
              + ("" if entry.get("deterministic", True) else "  NONDETERMINISTIC")
              + (f"  ROWS GROW {entry['rows_grew_on_rerun']}" if entry.get("rows_grew_on_rerun") else ""))
    meta_results = []
    for m in metas:
        base = next(c for c in cases if c["id"] == m["base"])
        inputs = dict(base["inputs"])
        src = inputs[m["input"]]
        paths = src if isinstance(src, list) else [src]
        new_paths = []
        for p in paths:
            text = open(os.path.join(spec["workdir"], p)).read()
            out = os.path.join(tmp, f"{m['id']}-{os.path.basename(p)}")
            open(out, "w").write(transform(text, m["transform"]))
            new_paths.append(out)
        inputs[m["input"]] = new_paths if isinstance(src, list) else new_paths[0]
        db = os.path.join(tmp, f"meta-{m['id']}.db") if use_db else None
        res = run(spec, inputs, db)
        base_out = by_id[m["base"]].get("output")
        holds = res["status"] == "OK" and base_out is not None and \
            strip(res["output"], ignore) == strip(base_out, ignore)
        meta_results.append({"id": m["id"], "base": m["base"], "transform": m["transform"], "relation": "same",
                             "holds": holds, "status": res["status"], "output": res.get("output"),
                             "base_output": base_out})
        print(f"{'HOLDS' if holds else 'BROKEN':13} {m['id']:24} {m['transform']} on {m['base']}")
    report = {"command": spec["command"], "cases": results, "metamorphic": meta_results,
              "dimensions": sorted({(k, v) for r in results for k, v in r["dims"].items()})}
    json.dump(report, open(a[a.index("--out") + 1], "w"), indent=1, default=list)
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("\n" + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())) +
          f"; metamorphic {sum(m['holds'] for m in meta_results)}/{len(meta_results)} hold")


if __name__ == "__main__":
    main()
