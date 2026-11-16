# Example: a customer deck in both templates

The building-pitch-decks skill run on this repo's token audit bundle. One `deck.json` builds both looks.

| File | What it is |
|---|---|
| `deck.json` | The content: 14 slides with notes and sources |
| `report-shot.png` | Grayscale screenshot of the real audit report, used on the "inside" slide |
| `token-audit-light.pptx` | Light template |
| `token-audit-dark.pptx` | Dark ("Mono") template |
| `preview-light.png`, `preview-dark.png` | Keynote's render of all 14 slides |

The numbers come from `test/example-token-audit`, a test agent with planted problems run against a simulated API, and the slides say so. The industry figures (Menlo Ventures, Gartner, Microsoft Research via CIO.com) are cited in the speaker notes. The ROI slide is labeled an estimate, with its assumptions on the slide.

## Rebuild

From the repo root:

```bash
S=src/general/building-pitch-decks/scripts
python3 $S/build_deck.py test/example-pitch-deck/deck.json test/example-pitch-deck/token-audit-light.pptx --template light
python3 $S/build_deck.py test/example-pitch-deck/deck.json test/example-pitch-deck/token-audit-dark.pptx --template dark
python3 $S/export_keynote.py test/example-pitch-deck/token-audit-dark.pptx --key token-audit-dark.key --png /tmp/slides
```
