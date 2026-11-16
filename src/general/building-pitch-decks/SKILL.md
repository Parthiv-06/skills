---
name: building-pitch-decks
description: Use when asked for a PPT, PowerPoint, Keynote, slide deck, pitch deck, or customer presentation about an application, product, agent, or agentic bundle; or when a deck must show the problem, its cost, the solution, proof, and ROI to customers.
---

# Building Pitch Decks

## Overview

One customer deck, 14 slides, one fixed story: the problem, what it costs, how we solve it, proof, return, next step. The content goes in `deck.json`, and a script turns it into a native `.pptx` in one of two templates. Keynote turns that into a `.key` file.

**Core principle:** every number is sourced, measured, or labeled as an estimate. A deck that invents a statistic fails, however good it looks.

## Step 1: Ask two questions first

Before any research or writing, call AskUserQuestion once, with both questions. Leave a question out only when the request already answers it.

1. **Template** (header "Template"):
   - **Light (v2 professional):** white Apple-style slides, numbered sections, a footer, and gradient headline numbers.
   - **Dark (Mono):** black cover and closing slides with silk line art, monochrome cards, and a bar chart.
2. **Format** (header "Format"):
   - **PowerPoint (.pptx):** opens in PowerPoint, Keynote, and Google Slides.
   - **Keynote (.key):** for presenting on a Mac.

If they pick .key, run `python3 -c "import subprocess;print(subprocess.run(['osascript','-e','id of application \"Keynote\"'],capture_output=True,text=True).stdout)"`. If it doesn't print `com.apple.Keynote`, say Keynote isn't installed and offer the .pptx instead.

## Step 2: Set up

Check the libraries with `python3 -c "import pptx, PIL"`. If that fails, create a virtualenv: `python3 -m venv ~/.venvs/pitch-decks && ~/.venvs/pitch-decks/bin/pip install python-pptx pillow`. Then run every script below with that Python.

## Step 3: Gather the content

1. **The project and the room.** Name the product. The audience defaults to decision-makers at a customer. Record it in `audience`.
2. **Learn the product** from its code, README, agents, skills, tests, or docs, or from web search for a public product. This feeds the flow, inside, trust, and stack slides.
3. **Industry numbers** (problem, cost, compare): web search. Prefer analyst reports, government data, and neutral surveys. Each number gets its source in that slide's `sources`, plus a one-line `footnote` or `source` on the slide.
4. **Proof** (before_after, proof): numbers come only from real tests, evals, or benchmarks in the repo, or from the user. Say on the slide when a result comes from a test setup. If there are no results, the slide says how results will be measured.
5. **ROI** (roi): show the math in `notes` and the assumptions in `assumptions`, and label it an estimate. Ask the user for the customer's real volume and pricing when the request gives them.
6. **Product image (optional)**: if the product has a page or UI, screenshot it with `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars --user-data-dir=<scratch dir> --window-size=1440,1000 --screenshot=<out.png> <url or file:// path>`. For the dark template, convert it with `python3 scripts/make_art.py gray <in.png> <out.png> --box L T R B`. Set it as `image` on the inside slide.

## Step 4: Write deck.json and build

Write `deck.json` following [references/deck-json.md](references/deck-json.md). A full worked example is `test/example-pitch-deck/deck.json` in this repo. Then run (paths relative to this skill's folder):

```bash
python3 scripts/build_deck.py deck.json decks/<slug>.pptx --template light   # or dark
```

The script checks every role, field, item count, source, and image. It lists every problem and builds nothing until they are fixed. `WARN overflow` means text won't fit its box: shorten it or add a `\n` line break.

## Step 5: Look at every slide

- **Keynote installed:** run `python3 scripts/export_keynote.py decks/<slug>.pptx --png <scratch>/slides`, then read every PNG. Fix overlaps, a single word alone on a line (use `\n`), and crowding, rebuild, and look again.
- **No Keynote:** run `python3 scripts/preview_deck.py decks/<slug>.pptx <scratch>/s`. It gives approximate PNGs without images or shadows, so tell the user the slides weren't checked in a real renderer.

Keynote may show a "can't be imported" alert. The script never clicks dialogs: ask the user to close it, and report what it said.

## Step 6: Deliver

- **.pptx:** give `decks/<slug>.pptx`.
- **.key:** run `python3 scripts/export_keynote.py decks/<slug>.pptx --key decks/<slug>.key --pdf decks/<slug>.pdf`, then give the .key and the PDF.

In chat, give the file path, the three strongest numbers in one line each, and every `[placeholder]` the user must replace (customer name, contact details).

## The 14 slides (fixed order)

| # | Role | Says |
|---|---|---|
| 1 | cover | Product name, tagline, one-line promise |
| 2 | problem | How big the industry's leak is (sourced number) and 3 ways it leaks |
| 3 | cost | 2 sourced cost stats, plus 3 ways it's handled today and why each falls short |
| 4 | statement | Where we come in, in one sentence |
| 5 | flow | How it works: input plus 4 steps |
| 6 | inside | What's inside: 3–4 parts, plus an optional product screenshot |
| 7 | before_after | One real case, before and after |
| 8 | proof | 3 measured results, plus an optional bar chart |
| 9 | roi | 3 return numbers, with assumptions |
| 10 | compare | Us vs. the existing ways |
| 11 | trust | 4 safety facts |
| 12 | stack | 3 setup facts |
| 13 | rollout | 4 steps from pilot to everything |
| 14 | closing | The ask, a call-to-action button, contact details |

## Common mistakes

| Mistake | Fix |
|---|---|
| Building before asking the two questions | Ask both in one AskUserQuestion call, first |
| An industry number with no source | Web search; put the URL in `sources` and a short source line on the slide |
| Test results presented as customer results | Say "test agent" or "simulated" in the footnote |
| An ROI figure with no visible assumptions | Fill `assumptions` and show the math in `notes` |
| Hand-editing the .pptx after building | Change `deck.json` and rebuild, so both templates stay in sync |
| Handing over without looking at the slides | Export PNGs (Keynote) and read every slide |
| Copying a reference template's logos or photos | Use the generated art and the product's own screenshots |
