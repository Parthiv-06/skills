"""Check an agent design against the production rules, then write its page, diagram, and test spec.
Strict: nothing is written until every rule passes, including the 5-example generality proof."""
USAGE = """Usage:
  python3 build_design.py design.json OUT_DIR

Writes OUT_DIR/design.html, OUT_DIR/flow.json (for make_flow_excalidraw.py), and OUT_DIR/usecase.json
(the variation matrix, acceptance bar, and test plan that checking-agent-readiness tests against).

Rules (each failure is listed; fix them all, then re-run):
  options        2+ architectures compared, exactly one chosen, each with pros and cons
  requirements   every requirement maps to 1+ components and 1+ tests; every component serves one
  variation      3+ dimensions, 2+ values each
  model          entities with typed fields, none named after a unit or currency (rate_usd_per_kg);
                 rule types catalogued with parameters
  proof          5+ examples, together covering every dimension value, each a JSON instance of the model
                 with no field the model lacks and every required field present
  model steps    a component of kind "model" never computes (no calculate/sum/total/price math), has a
                 fallback, and feeds a code component that validates it
  review         a "person" component exists, and a component routes low confidence to it
  services       every external service: docs URL, limits, pricing, data_residency, failure_mode, checked_on
  risks          5+, each with likelihood, impact, mitigation, and how it is detected
  eval           acceptance thresholds, 2+ metamorphic relations, 1+ abstain and 1+ adversarial case,
                 a held-out set kept unseen while building, and a shadow run before go-live
  build_plan     steps with a done_when each"""
import html
import json
import os
import re
import sys

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "design-template.html")
KINDS = ("input", "model", "code", "store", "service", "person", "output")
TYPES = {"string": str, "number": (int, float), "integer": int, "boolean": bool, "date": str, "json": (dict, list),
         "list": list, "enum": str}
SHAPED = re.compile(r"(^|_)(usd|eur|gbp|inr|jpy|kg|kgs|lb|km|pallet|parcel|tonne|per)(_|$)", re.I)
MATH = re.compile(r"\b(calculat|comput|sum|total|multipl|arithmetic|apply (the )?(rate|price|discount))", re.I)


def check_instance(model, inst, where):
    errs = []
    ents = {e["name"]: e for e in model["entities"]}
    for ent_name, value in inst.items():
        if ent_name not in ents:
            errs.append(f"{where}: '{ent_name}' is not an entity in the model")
            continue
        fields = {f["name"]: f for f in ents[ent_name]["fields"]}
        for row in value if isinstance(value, list) else [value]:
            for k, v in row.items():
                if k not in fields:
                    errs.append(f"{where}: {ent_name}.{k} is not in the model; a general model absorbs this without "
                                "a new field (put it in a typed rule's parameters)")
                    continue
                f = fields[k]
                if v is not None and not isinstance(v, TYPES.get(f["type"], object)):
                    errs.append(f"{where}: {ent_name}.{k} should be {f['type']}")
                if f["type"] == "enum" and v not in f.get("values", []):
                    errs.append(f"{where}: {ent_name}.{k} = {v!r} is not one of {f.get('values')}")
                if f["type"] == "date" and v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v)):
                    errs.append(f"{where}: {ent_name}.{k} should be YYYY-MM-DD")
            for name, f in fields.items():
                if f.get("required") and name not in row:
                    errs.append(f"{where}: {ent_name}.{name} is required")
    return errs


def check(d):
    errs = []

    def need(cond, msg):
        if not cond:
            errs.append(msg)

    for k in ("title", "summary", "use_case"):
        need(str(d.get(k, "")).strip(), f"{k}: required")
    opts = d.get("options", [])
    need(len(opts) >= 2, "options: compare 2+ architectures")
    need(sum(1 for o in opts if o.get("chosen")) == 1, "options: exactly one must be chosen")
    for o in opts:
        need(o.get("pros") and o.get("cons"), f"options.{o.get('name')}: needs pros and cons")
    comps = {c["id"]: c for c in d.get("components", [])}
    stages = d.get("stages", [])
    for c in comps.values():
        need(c.get("kind") in KINDS, f"components.{c['id']}: kind must be one of {KINDS}")
        need(isinstance(c.get("stage"), int) and 0 <= c["stage"] < len(stages), f"components.{c['id']}: stage index")
        need(c.get("does"), f"components.{c['id']}: say what it does")
        if c.get("kind") == "model":
            need(not MATH.search(c.get("does", "")), f"components.{c['id']}: a model step must not compute; "
                 "it reads and classifies, code does the math")
            need(c.get("fallback"), f"components.{c['id']}: model steps need a fallback")
    edges = d.get("edges", [])
    for e in edges:
        need(e.get("from") in comps and e.get("to") in comps, f"edges: unknown component in {e}")
    for c in comps.values():
        if c.get("kind") == "model":
            need(any(e["from"] == c["id"] and comps.get(e["to"], {}).get("kind") == "code" for e in edges),
                 f"components.{c['id']}: a model step must feed a code step that validates its output")
    people = [c for c in comps.values() if c.get("kind") == "person"]
    need(people, "components: no person to review what the agent is unsure about")
    need(any(e["to"] in {p["id"] for p in people} for e in edges), "edges: nothing routes to the reviewer")
    reqs = d.get("requirements", [])
    need(reqs, "requirements: list them")
    served = set()
    for r in reqs:
        need(r.get("components") and all(x in comps for x in r["components"]),
             f"requirements.{r.get('id')}: map to existing components")
        need(r.get("tests"), f"requirements.{r.get('id')}: name the tests that prove it")
        served |= set(r.get("components", []))
    for cid, c in comps.items():
        need(cid in served or c["kind"] in ("input", "output", "store", "person"),
             f"components.{cid}: no requirement needs it")
    dims = d.get("variation", {}).get("dimensions", [])
    need(len(dims) >= 3, "variation.dimensions: 3+ needed")
    for dm in dims:
        need(len(dm.get("values", [])) >= 2, f"variation.{dm.get('name')}: 2+ values needed")
    model = d.get("model", {})
    need(model.get("entities"), "model.entities: required")
    need(model.get("rule_types"), "model.rule_types: catalogue the rule types and their parameters")
    for e in model.get("entities", []):
        need(not SHAPED.search(e.get("name", "")), f"model.{e.get('name')}: entity named after one input's unit or "
             "currency; a general model keeps those as values")
        for f in e.get("fields", []):
            need(f.get("type") in TYPES, f"model.{e['name']}.{f.get('name')}: type must be one of {sorted(TYPES)}")
            need(not SHAPED.search(f.get("name", "")), f"model.{e['name']}.{f.get('name')}: field named after one "
                 "input's unit or currency; store unit and currency as values or rule parameters")
    proofs = d.get("proof", [])
    need(len(proofs) >= 5, f"proof: {len(proofs)} examples; show 5+ differently shaped inputs mapped into the model")
    covered = {(k, v) for p in proofs for k, v in p.get("dims", {}).items()}
    for dm in dims:
        for v in dm.get("values", []):
            need((dm["name"], v) in covered, f"proof: no example covers {dm['name']} = {v}")
    if model.get("entities"):
        for p in proofs:
            errs += check_instance(model, p.get("instance", {}), f"proof.{p.get('name')}")
    rule_names = {r["name"] for r in model.get("rule_types", [])}
    for p in proofs:
        for rows in [v for v in p.get("instance", {}).values() if isinstance(v, list)]:
            for x in rows:
                if "rule_type" in x:
                    need(x["rule_type"] in rule_names, f"proof.{p.get('name')}: rule type {x['rule_type']} "
                         "is not in model.rule_types")
    for s in d.get("services", []):
        for k in ("used_for", "limits", "pricing", "data_residency", "failure_mode", "checked_on"):
            need(str(s.get(k, "")).strip(), f"services.{s.get('name')}.{k}: required")
        need(str(s.get("docs", "")).startswith("http"), f"services.{s.get('name')}.docs: link the page you checked")
    risks = d.get("risks", [])
    need(len(risks) >= 5, "risks: 5+ needed")
    for r in risks:
        need(all(r.get(k) for k in ("risk", "likelihood", "impact", "mitigation", "detected_by")),
             f"risks: '{str(r.get('risk'))[:40]}' needs likelihood, impact, mitigation, detected_by")
    ev = d.get("eval", {})
    need(ev.get("acceptance"), "eval.acceptance: thresholds required")
    need(len(ev.get("metamorphic", [])) >= 2, "eval.metamorphic: 2+ relations")
    need(ev.get("abstain"), "eval.abstain: 1+ input the agent must hand to a person")
    need(ev.get("adversarial"), "eval.adversarial: 1+ hostile input")
    need(str(ev.get("held_out", "")).strip(), "eval.held_out: real samples never looked at while building, kept for the final score")
    need(str(ev.get("shadow", "")).strip(), "eval.shadow: how it runs beside the current process, with no side effects, before go-live")
    plan = d.get("build_plan", [])
    need(plan and all(s.get("done_when") for s in plan), "build_plan: each step needs done_when")
    return errs


def main():
    a = sys.argv[1:]
    if len(a) != 2 or a[0] in ("-h", "--help"):
        sys.exit(USAGE)
    d = json.load(open(a[0]))
    errs = check(d)
    if errs:
        sys.exit(f"design.json fails {len(errs)} rule(s):\n  " + "\n  ".join(errs))
    os.makedirs(a[1], exist_ok=True)
    flow = {"title": d["title"], "stages": d["stages"],
            "nodes": [{"id": c["id"], "label": c["name"], "sub": c.get("sub", ""), "kind": c["kind"], "stage": c["stage"]}
                      for c in d["components"]],
            "edges": d["edges"]}
    json.dump(flow, open(os.path.join(a[1], "flow.json"), "w"), indent=1)
    usecase = {"use_case": d["use_case"], "dimensions": d["variation"]["dimensions"], "acceptance": d["eval"]["acceptance"],
               "metamorphic": d["eval"]["metamorphic"], "abstain": d["eval"]["abstain"],
               "adversarial": d["eval"]["adversarial"], "held_out": d["eval"]["held_out"],
               "shadow": d["eval"]["shadow"], "requirements": d["requirements"],
               "note": "Turn this into cases.json for checking-agent-readiness: one golden case per dimension value, "
                       "plus the abstain, adversarial, and metamorphic entries."}
    json.dump(usecase, open(os.path.join(a[1], "usecase.json"), "w"), indent=1)
    page = open(TEMPLATE).read().replace("{{TITLE}}", html.escape(d["title"]))
    page = page.replace("{{DATA}}", json.dumps(d, indent=1, ensure_ascii=False).replace("</", "<\\/"))
    open(os.path.join(a[1], "design.html"), "w").write(page)
    print(f"All rules pass. Wrote {a[1]}/design.html, flow.json, usecase.json "
          f"({len(d['components'])} components, {len(d['proof'])} proofs, {len(d['requirements'])} requirements)")


if __name__ == "__main__":
    main()
