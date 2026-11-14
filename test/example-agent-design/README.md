# Example: designing an agent that works for every supplier

The brief ([requirements.md](requirements.md)) asks for an agent that checks supplier invoices against contracts and holds overcharged ones in SAP. It gives one sample contract and invoice, and these constraints: 50 contracts and 2,000 invoices a month, data stays in the EU, USD 0.50 per invoice, 8 weeks with one engineer, and Google Document AI, the Claude API, Postgres, SAP S/4HANA, and Slack as services.

## What the skill produced

| File | What it is |
|---|---|
| [design.html](design.html) | The decision and its reasons: 3 architectures compared, requirements traced to components and tests, the data model, services checked against their current docs, risks, the eval plan, and an 8-week plan. No diagrams. |
| [design.excalidraw](design.excalidraw) | The architecture: 19 components in 8 stages, 21 arrows, none crossing and none through a box. Open at [excalidraw.com](https://excalidraw.com). |
| [usecase.json](usecase.json) | The acceptance test: variation dimensions, thresholds, metamorphic, abstain, and adversarial cases. Turn it into `cases.json` and run it with checking-agent-readiness once the agent is built. |
| [design.json](design.json) | The source that the page, the diagram, and the test file are built from. |

Rebuild everything with `python3 ../../src/agents/designing-general-agents/scripts/build_design.py design.json .`, which refuses to write anything until every rule passes.

## The design in two lines

Claude reads each contract once into typed price rules (with the clause and an exact quote), a finance reviewer approves them, and plain code prices every invoice line against the rules in force on its date. Claude only reads and classifies, a fixed list of reasons sends anything uncertain to a person, and a new supplier means new rows, never new code, tables, or prompts.

## What the research changed

- **The Claude API named in the brief breaks the EU rule.** Anthropic's own API processes in the US or globally. The design reaches Claude through Google Vertex AI's EU endpoint instead, at about 10% more, and flags in week 1 to confirm it is generally available.
- **Document AI uses its `eu` location, not europe-west3**, because Frankfurt does not offer the Layout Parser that keeps rate-card tables intact.
- **The sample invoice has two overcharges.** Line 3's fuel surcharge is taken on the contract freight (432.00), not the billed freight (438.00).
- **The SAP payment hold is the biggest risk.** The block probably has to go on the open supplier item, not the invoice, and that is untested, so week 1 spikes it.
- Service limits, prices, and regions are as read from each vendor's docs on 2026-11-14, with the link in the page's services table; they change, so re-check before relying on them.
- Estimated cost is about USD 0.04 per invoice against the 0.50 limit. This is an estimate from list prices, not a measurement.

## How it compares with doing it without the skill

An agent given the same brief and told not to use any skill reached the same core design (compile contracts to rules once, price in code, review anything uncertain, Claude through Vertex AI) and also drew a clean diagram. What the skill added:

- **A checked data model.** Six differently shaped suppliers (road freight, German warehousing, a parcel zone matrix, an amendment with a diesel index, air freight in another currency, an expired contract) are written as instances of one model, and the build fails if any needs a field the model lacks. The unskilled design describes its rule types in prose.
- **A test file the next skill can run.** `usecase.json` carries the dimensions, thresholds, and the abstain, adversarial, and metamorphic cases.
- **Every service has its limits, price, region, failure behavior, and the date it was checked, and every risk has a way it will be detected.** Rules the build refuses to pass without.

What the unskilled design had that the skill lacked, and now requires: a set of real suppliers held out while building, and a shadow run beside the current process before go-live (`eval.held_out`, `eval.shadow`).
