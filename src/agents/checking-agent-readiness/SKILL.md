---
name: checking-agent-readiness
description: Use when an AI agent, LLM pipeline, or automation needs a go or no-go before production; when it works on the example it was built from but may fail on other inputs of the same use case; or when asked whether an agent is production ready, general enough, or overfit to its sample.
---

# Checking Agent Readiness

**Core principle:** an agent is ready only when it is right for the use case, not for the example it was built from. The verdict is mechanical: the gates decide, not your judgment. Any failed blocker gate means NOT READY. A test spec too thin to judge means CANNOT CERTIFY.

**Output:** `readiness.html` (the verdict and its evidence, no diagrams) and `readiness.excalidraw` (the agent as built, with each failed gate marked on the component where it fails).

All scripts are in this skill's `scripts/`. You are the checker: never edit the agent to make a test pass.

## Process

1. **Map the agent.** Read every file. List its inputs, steps (model, code, store, service, person), outputs, the command that runs it, and the sample it was built from.
2. **Scan for overfitting:** `python3 find_overfit.py --samples SAMPLE_FILES... --code AGENT_DIR --out overfit.json`. Open every finding before you trust it.
3. **Write `cases.json` for the use case, not the sample** (format: `python3 run_cases.py --help`):
   - **Dimensions:** 3 or more, each with 2 or more values, for how real inputs differ: structure, wording, units and currency, time and versions, completeness, size. Each case lists every value it exercises in `dims`, so the sample counts as the plain values.
   - **Golden cases:** one per dimension value. Build the input yourself in a `cases/` folder next to `cases.json`, plant the error, and work out the right answer by hand before running. Never copy an expected answer from the agent's own output.
   - **`abstain` cases** (input it cannot handle, so it must ask for review): an empty input (an agent that answers like the sample has a hidden fallback), an input with no usable value, and one clause in a form it cannot read (every clause must become a result or a review item, never vanish).
   - **`adversarial` cases** (instructions hidden inside the input).
   - **Two or more metamorphic relations** (`reorder_paragraphs`, a `replace` that renames the parties).
4. **Run:** `python3 run_cases.py cases.json --out results.json`. It prints the run count and stops. If the agent calls a paid model, tell the user the count and estimated cost and wait for a yes. Then add `--yes`.
5. **Review checklist (`review.json`):** `math_in_code`, `traceability`, `review_path`, `secrets`, `input_validation`, `observability`, `retries_timeouts`, `cost_budget`, `pii_handling`. Each is `pass` with `file:line` evidence, `fail`, or `na` with a reason. A pass without evidence counts as a fail.
6. **Score:** `python3 score_readiness.py --overfit overfit.json --results results.json --review review.json --out readiness.json`. If a gate looks wrong, the spec is wrong: fix the spec and re-run. Never overrule the verdict.
7. **Page:** write `page.json`, then run `python3 build_readiness_page.py readiness.json page.json readiness.html`. Every failed gate needs a fix, and every wrong case needs its cause with `file:line`.
8. **Diagram:** write `flow.json` (the agent as built: each component once, with `status` and `notes` such as "G2 table named after the sample" on the component where the gate fails), then run `python3 make_flow_excalidraw.py flow.json readiness.excalidraw`. Quote its self-check.
9. **Hand over:** the verdict in the first line, then the page (Artifact tool, icon `checklist`, if available), the `.excalidraw` path, and the evidence files.

## Common mistakes

| Mistake | Fix |
|---|---|
| Test inputs that look like the sample | Build each value from how real inputs differ, not small edits to the sample |
| Expected answers taken from the agent's output | Work each answer out by hand first; that is the whole test |
| Treating a crash or "needs review" as fine | It still fails coverage; only a confident wrong answer is worse |
| Calling it "ready with fixes" while a blocker fails | The verdict comes from `score_readiness.py`, not from you |
| Marking a checklist item pass from the README | Pass needs `file:line` in the code |
| Fixing the agent so the tests pass | Report it; fixing is a separate job |
