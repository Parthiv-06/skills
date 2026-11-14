# Example: is this agent ready for production?

Two versions of the same agent, which checks supplier invoices against supplier contracts. Both were built from one sample (the Acme Freight contract and a 3-line invoice) and both pass it. The question the skill answers is whether they work for the next supplier.

| | v1 | v2 |
|---|---|---|
| Built as | the quick way: regexes plus the sample's values and names in code | a general rule model: typed price rules with dates, review items, evidence |
| Verdict | **NOT READY** | **NOT READY** |
| Cases passed | 3 of 18 | 9 of 27 |
| Confident wrong answers | 13 | 6 |
| Crashes | 2 | 3 |
| Blocker gates failed | 8 (G1 G2 G4 G5 G6 G7 G8 G9) | 3 (G4 G5 G7) |
| Major gates failed | 2 (G10 G11) | 1 (G10) |

The point of v2 is that it fails differently: it is general where v1 is not (nothing from the sample in the code, one schema for every input, re-runs add nothing, planted instructions are ignored), and it still fails on what a checker has to try. An invoice in EUR against a USD contract is compared number for number, with no flag and no review (`v2/agent.py:144-199`, the contract's currency is stored as NULL at `:116`). An amendment's date is lost unless it sits on the same line as the price. A double space turns graduated tiers into one flat price.

## What is in each folder

```
v1/ and v2/
  agent.py, README.md, sample/     the agent as it was handed over, unchanged
  readiness.html                   the verdict and its evidence (no diagrams)
  readiness.excalidraw             the agent as built, failing gates marked where they fail
  readiness/                       the evidence behind the verdict
    cases.json, cases/             the test spec and its inputs; each answer worked out by hand
    results.json                   what the agent did on each case
    overfit.json                   sample names and values found in the code
    review.json                    the production checklist, with file:line evidence
    readiness.json                 the gate scores (the verdict is computed from this)
    flow.json, page.json           what the diagram and the page were built from
```

## Run it again

The agent makes no paid calls, so the cases run for free and give the same answers each time:

```bash
python3 ../../src/agents/checking-agent-readiness/scripts/run_cases.py v2/readiness/cases.json --out /tmp/results.json --yes
```

Open `v1/readiness.html` and `v2/readiness.html` in a browser, and the `.excalidraw` files at [excalidraw.com](https://excalidraw.com).

## How it was made

An agent that had not seen the answer key was given only the skill and each agent folder. It read the code, wrote the cases (inputs built from how real contracts and invoices differ, answers worked out by hand), ran them, scored the gates, and wrote both files. The scores here were re-run afterwards and came out the same.
