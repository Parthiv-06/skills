# deck.json format

One file feeds both templates. `slides` must hold exactly the 14 roles in this order: cover, problem, cost, statement, flow, inside, before_after, proof, roi, compare, trust, stack, rollout, closing. `build_deck.py` rejects anything else.

## Top level

| Field | Required | Example |
|---|---|---|
| `project` | yes | `"Token Audit"` |
| `date` | yes | `"November 2026"` |
| `initials` | no | `"TA"`. Used in the dark mark; defaults to the first letters of `project` |
| `for` | no | `"For teams running AI agents"`. The light cover's label |
| `audience` | no | Who the deck is for. Not shown on slides |
| `preparedFor` | no | `"Acme Corp"`. Defaults to `[Customer name]` |
| `confidential` | no | `true` (default) adds "Confidential" to the cover and footer |
| `contact` | no | `["Jane Doe", "jane@co.com", "+1 555 0100"]`. Shown on the closing slide |

## Fields every slide may have

- `role` (required).
- `notes`: speaker notes, meaning what to say.
- `sources`: a list of URLs or file paths, added to the notes.
- `footnote`: a small line at the bottom of the slide.
- `eyebrow`: overrides the light theme's section label.

Titles are always `[loud part, quiet part]`, shown as black then gray: `["Costs climb.", "Today's fixes miss the cause."]`. Use `\n` inside any text to force a line break.

## Fields per role

| Role | Required fields (counts are enforced) | Optional |
|---|---|---|
| cover | `tagline` (dark only, in quotes), `promise` | |
| problem | `number`, `numberLabel`, `source`, `heading` [loud, quiet], `aside`, `leaks` (3 × `{title, body}`); needs `sources` | `panelLabel` |
| cost | `title`, `stats` (2 × `{number, label}`), `approaches` (3 × `{name, gap}`), `footnote`; needs `sources` | `approachesLabel` |
| statement | `big` (≤ 4 words), `line` | |
| flow | `title`, `nodes` (5 × `{label, sub}`; node 1 is the input), `caption` | |
| inside | `title`, `items` (3–4 × `{title, body}`) | `kicker` per item (light), `image` (path relative to deck.json) |
| before_after | `title`, `before` and `after`, each `{label, number, unit, points: [3 lines]}` | |
| proof | `title`, `stats` (3 × `{number, label, how}`) | `chart: {title, subtitle, bars: [{label, value}]}` (dark draws it) |
| roi | `title`, `stats` (3 × `{number, label, how}`), `assumptions`; needs `sources` | `highlight` (dark: which card is black, default 1) |
| compare | `title`, `columns` (3–4 names, ours included), `us` (index of ours), `rows` (`{label, values}`: one per column, `"yes"`, `"no"`, or short text such as `"Partly"`) | |
| trust | `title`, `items` (4 × `{title, body}`) | |
| stack | `title`, `items` (3 × `{label, body}`) | |
| rollout | `title`, `steps` (4 × `{when, title, body}`) | |
| closing | `headline`, `sub`, `cta` | `big` (dark, default "Thank you.") |

## Length guide

These lengths keep slides clean; the build warns when text overflows.

- Titles: 2–5 words per part.
- Card bodies: 6–14 words.
- `aside` and `caption`: one sentence.
- Numbers: 6 characters or fewer (`$177B`, `98.7%`, `6 of 6`).
