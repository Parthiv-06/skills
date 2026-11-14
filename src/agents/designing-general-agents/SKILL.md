---
name: designing-general-agents
description: Use when designing or planning an AI agent, LLM pipeline, or automation from requirements and the external services it will use, especially when the only example is one document or dataset; or when asked for the best way to build an agent that works in production for every input, not just the demo.
---

# Designing General Agents

**Core principle:** design for the family of inputs, never the example. The standard model must be proven general by mapping 5 or more differently shaped inputs into it without changing it. Models read and classify; code does all the math; a person reviews anything uncertain.

**Output:**
- `design.html`: the decision and its reasons, no diagrams;
- `design.excalidraw`: the architecture;
- `usecase.json`: the acceptance test that the checking-agent-readiness skill runs later.

All scripts are in this skill's `scripts/`.

## Process

1. **Requirements.** List R1, R2… covering functions and constraints (data residency, budget, volume, latency, deadline). Anything unclear goes into `open_questions`; never invent an answer.
2. **Widen the use case.** Write 3 or more variation dimensions, each with 2 or more values, drawn from the samples, the requirements, and how such inputs differ in the real world (research it).
3. **Standard model.** Entities plus a catalogue of typed rule types. Differences between inputs become rule rows with parameters. Never create a table, column, view, or prompt per input.
4. **Prove it.** Write 5 or more realistic examples, each from different dimension values, as instances of the model. Together they must cover every value.
5. **Pipeline.** Components by stage and kind (`input`, `model`, `code`, `store`, `service`, `person`, `output`):
   - each `model` step outputs a confidence score, has a fallback, and feeds a `code` validator;
   - all arithmetic happens in `code`;
   - low confidence routes to a `person`;
   - storage is idempotent (keyed by a hash of the content);
   - every output traces back to its source.
6. **Services.** For each external service, read its current docs on the web for limits, pricing, data regions and failure behavior. Record the URL and the date, and give a verdict: `fit`, `risk`, or `replace`. For library choices, use the researching-existing-solutions skill.
7. **Decide.** Compare 2 or more architectures with pros and cons, and choose one. Record each decision and the alternative it beat.
8. **Plan for failure:** 5 or more risks, each with mitigation and detection; an eval plan (acceptance thresholds, 2 or more metamorphic relations, abstain and adversarial cases, real samples held out while building, and a shadow run beside the current process before go-live); and a build plan with `done_when` for every step.
9. **Build:** `python3 build_design.py design.json OUT_DIR`. Fix every rule it lists until it passes. Then run `python3 make_flow_excalidraw.py OUT_DIR/flow.json OUT_DIR/design.excalidraw` and quote its self-check.
10. **Hand over:**
    - the recommendation in two lines;
    - the page (Artifact tool, icon `blueprint`, if available);
    - the `.excalidraw` path;
    - `usecase.json`, the acceptance test to run with checking-agent-readiness once the agent is built.

## design.json

Run `python3 build_design.py --help` for every rule. The keys are:

```
title, summary, use_case
requirements [{id, text, components: [ids], tests: [names]}]
variation {dimensions: [{name, values: [...]}]}
model {entities: [{name, purpose, fields: [{name, type, required?, values?, note?}]}],
       rule_types: [{name, params, example}]}
proof [{name, source, dims: {dimension: value}, instance: {entity: row or [rows]}}]      5+
stages [names], components [{id, name, kind, stage, does, why, fails_how, fallback}], edges [{from, to, label?}]
services [{name, used_for, docs, limits, pricing, data_residency, failure_mode, checked_on, verdict}]
options [{name, summary, pros, cons, chosen}], decisions [{decision, because, alternatives}]
risks [{risk, likelihood, impact, mitigation, detected_by}]
eval {acceptance: {...}, metamorphic: [...], abstain: [...], adversarial: [...], held_out, shadow}
build_plan [{when, work, done_when}], open_questions [...]
```

## Common mistakes

| Mistake | Fix |
|---|---|
| A schema shaped by the sample (columns named after its clauses) | Typed rule rows with parameters; the proof step catches this |
| A model step that computes totals or applies prices | The model extracts; code calculates |
| No path for "not sure" | A `person` component, with confidence routed to it |
| Service facts from memory | Current docs, with the URL and date |
| One architecture, presented as the answer | Compare 2 or more; say why the others lost |
| "We'll test on the sample" | The variation matrix plus acceptance thresholds, written into `usecase.json` |
