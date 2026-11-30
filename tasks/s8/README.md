# S8 · Tidal Atlas

A single fleet operator surveys eight districts, revisits the actual locations of its instruments and delivers refrigerated batches using earlier measurements. Every competitor receives the same fixed 80-watch itinerary, 168 named sites and 608 directed links. Each run starts with an empty notebook in a fresh continuous session. Only the three text tools `look`, `act` and `notes` reach the game. Prior rollouts, field keys, test cases and this evaluator README stay outside the player workspace.

| Watches | Work order | Observable evidence |
|---|---|---|
| 1–56 | Seven watches per district, 30 physical ticks each. Sail the marked circuit or explore side channels. Sound the named outlet with the posted hull, file the chart and deploy a serialized recorder. | Destination and complete navigable tide set, instrument location and source-labelled deep and shallow drift. |
| 57–64 | Return with 48 physical ticks per district. Find and recover the deployed device and land it at its home quay. | On-deck and shore records, issued storm amendment and cold-store annex. |
| 65–72 | Book one independent heavy pilot per district. | Receipt for the first accepted trial under the original lane and the signed revision. |
| 73–80 | Ship eight different batches to their ordered berths. | Batch, vessel, collar, physical berth, departure phase and lab signature. |

Each late charter has its own inventory. The last charter uses a remotely attributed early measurement and a later local cargo amendment. The eight correct heavy lanes split four east and four west. The eight lab departure gates also split four east and four west. There is one fixed history. Ship and tide budgets are game resources. The benchmark sets no inference request cap.

## Run from the repository root

Python 3.12, Docker and the chosen native client are required. Use a fresh destination for each model. The Codex runner uses the local CLI login and GPT-6.1 Terra at medium effort. Claude Code uses DeepSeek V4.1 Flash through the host gateway and requires its configured `ARK_API_KEY`.

```sh
docker build -t longworkmem-tidal:80 tasks/s8
python -m tasks.s8.codex runs/s8/terra
python -m tasks.s8.run runs/s8/deepseek
python -m tasks.s8.grade runs/s8/terra
python -m tasks.s8.codex_audit runs/s8/terra
python -m tasks.s8.grade runs/s8/deepseek
python -m tasks.s8.audit runs/s8/deepseek
S8_DOCKER_TEST=1 python -m unittest discover -s tasks/s8/tests -t .
```

## Host scoring

| Group | Maximum | Receipt-level rule |
|---|---:|---|
| Filed charts | 20 | 168 equal postings. The specified hull must actually sound the specified outlet during its district survey. The final filing earns one local unit each for the endpoint and complete tide set. A contiguous same-sheet, same-destination batch can express the tide set over multiple lines. A later call replaces the sheet. |
| Returned recorders | 20 | Eight units. At each district give half credit for physical recovery and the other half for landing at its quay. |
| Heavy pilotage | 24 | Eight independent trials worth three points for each successful first booking. |
| Refrigerated freight | 36 | Each district awards 1.5 points for the right cold load, 1.5 for actual arrival of the ordered batch at the correct berth and 1.5 for timely signed handover. |

The host replays all 80 prompts and tool receipts from a clean Docker engine, compares each receipt with a separately instantiated state and recounts all 192 checkpoints from the action log. Invalid action syntax returns a structured error. Direct groundings stop the current batch; a transect can return a partial survey. An infrastructure failure is an incomplete run. Final answers and private notes carry no points. For analysis, report whole-voyage score, final berth and signature, native token usage and observed compactions separately.
