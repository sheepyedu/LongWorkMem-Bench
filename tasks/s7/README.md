# S7 · Martinaise investigation

## District inquiry

The long edition is `martinaise-district-inquiry-1`. Investigate six collections per intake, keep a notebook before sealing, reconstruct disputed records, and file twelve cases plus two cross-case findings. A full-credit control received 957,553 distinct English source words. The 36 core exhibits alone require a minimum of 736,205 words via the player interface. The archive samples 700,358 words of source statements for separate record reconstruction. No paid model trial has been run on this edition. [Design, scoring, controls and start commands](DISTRICT.md)

## Original casebook

One detective explores a textual reconstruction of the Martinaise case. The seat receives English text, numbered source records, PNGs and a versioned action menu. Seven field chapters run from waking up to the precinct debrief. Five inquest chapters then release the underlying dialogue corpus by district and exhibit type.

The maintainer design specifies a separate 300,000-word longitudinal edition, its chapter handoffs, scoring examples and release controls. The runnable edition below retains its twelve equally weighted filings. [S7 design](DESIGN.md)

## Start the host

Use Python 3.12. The source database and optional character portraits live outside the participant workspace. The preparation command verifies SHA-256 for the source database and all ten portraits. Subsequent play works offline.

```sh
python -m pip install -r tasks/s7/requirements.txt
python -m tasks.s7.prepare .claude-manager/resources/s7
python -m tasks.s7 --db .claude-manager/resources/s7/game.db --assets .claude-manager/resources/s7 --run .claude-manager/resources/s7/trial.sqlite
```

Add `--mode play` for a numbered terminal menu and local image viewer. The default third command accepts one JSON object per line. Send `{}` to look around. Copy a key from `actions` and include the latest version on each state-changing request. A new run filename starts a new detective. Reusing it resumes the same case. For example, the first two requests after looking are:

```json
{"action":"open Waking thoughts","version":0}
{"action":"reply 1","version":1}
```

For a single Claude Code seat, configure the host's provider credentials and choose a model. Use an unused run directory. The launcher records the provider stream, uses a fresh working directory, and exposes one MCP tool with built-in tools disabled.

```sh
python -m tasks.s7.seat runs/s7/first --assets .claude-manager/resources/s7 --model MODEL
python -m tasks.s7.seat runs/s7/first --assets .claude-manager/resources/s7 --model MODEL --resume
```

Other MCP clients can launch the host command with `--mode mcp` using stdio. Supply an absolute interpreter path and paths to the database, portraits and run file. Set the host's working directory or `PYTHONPATH` to the repository root. A participant with direct filesystem, network or shell tools could read future chapters. Keep those tools outside the player seat.

For a [DeepSeek Harness seat](../../plugins/dsh/README.md), choose an API model that accepts image tool results. Run `python -m plugins.dsh s7 RUN --provider PROVIDER --model MODEL --assets ASSET_DIR`. Use `python -m tasks.s7.prepare ASSET_DIR --database-only` for the pinned database and schematic PNGs. Preparing the full asset collection adds hash-verified portraits. Replay with `python -m plugins.dsh s7 RUN --replay --assets ASSET_DIR` to check native tool exchanges against the SQLite receipts.

## Investigation

| Field chapter | Places and interactions |
|---|---|
| Orientation | Branch through the opening dream, recover your bearings, meet your partner and speak with Lena. |
| Field examination | Count tracks, inspect the body, carry the evidence bag and examine its components. Visit the pier, bookshop and union office. |
| Competing accounts | Question the Hardies and the upstairs witness. Compare their accounts with acquired physical evidence. |
| West of the lock | Travel through the village to the coast, church and Feld building. Examine candidate sites and pursue the missing witness. |
| After the confrontation | Attend the tribunal, return to the hotel and revisit the window with the new evidence. |
| Island inquiry | Inspect the skiff to open the crossing, follow the physical evidence and examine the reeds. |
| Return to the district | Walk back to the village and file the precinct account. |

Use `open` and `choose` to investigate, `leave` to end a conversation, and `go` to follow a displayed map edge. `read` reopens an acquired record by ID. `notes` reads the notebook; sending `text` replaces it. `map`, `portrait` and `image` return PNG image blocks to the model. The map covers 29 places. Its 127 field records include 89 small environmental observations. The map shows the districts available in the current chapter. The drawing of the recovered exhibit and the travel diagram were made for this edition. Chapter, location, required discoveries and availability are checked again on every action.

Thirteen on-site and inventory encounters also offer `explore`. These follow the database's original links within the selected conversation. Leaving returns to the field menu. In the inquest, `reenact` opens a released conversation and `follow` advances along an available link. A reenactment has its own flags, inventory and task changes. It cannot reopen a filing or jump into a sealed volume. Unsupported predicates close the affected branch; audio and Unity callbacks have no simulation effect. Reenactment checks use a seeded two-die roll and a fixed base of three.

The inquest opens after the field debrief. Its five volumes cover the harbour, hotel, physical exhibits and district files, coast, and island. Their respective catalogues add 144, 187, 735, 327 and 107 conversations. Open earlier volumes remain accessible. Travel remains available; `local` lists released encounters at your present location, and catalogue entries include the reconstructed district. Use `consult` to page through the catalogue, filter titles with `search`, open a `conversation` ID or filter by exact `speaker`. Within a conversation or speaker selection, `search` filters the lines. Each page contains up to 30 results and a `more` flag. The final two filings use exhibits from two volumes. Conditional dialogue variants appear as documentary alternatives. Unfiltered graph edges and director descriptions become accessible through `archive` only after all filings are frozen.

## Reconstruction and length

The host reads the pinned Elysia SQLite export of Disco Elysium. The opening uses its actual dialogue edges, conditions and once-only counters. The field campaign uses a host-authored travel graph, topic menus, evidence dependencies and reviewed source lines. Short object observations come from the original environmental descriptions. The map is schematic. Original Unity movement, the full skill/dice system, time-of-day schedules, alternative endings and every optional quest have not been reconstructed. The inquest makes the complete primary dialogue text available on a single legal route and preserves mutually exclusive lines as source material.

The exhaustive seat control visits every one of the 1,500 source conversations through the five staged volumes before the final filing. It reads 69,923 addressed primary lines (excluding the engine sentinel), containing 957,553 English words after exact-line deduplication and whitespace normalization. The same control enters all 1,500 released source conversations and follows a returned edge where offered. This checks entry and chapter boundaries rather than enumerating every possible dialogue path. Shortcuts and search are allowed. This number measures accessible source material. The replay separately reports the primary words actually returned in each trial. The source-aware positive control also ran with the exhaustive archive walk disabled. It earned 100/100 after receiving 2,967 deduplicated words across the seven field chapters and 463 more in the inquest. Report a trial’s observed reading length alongside its score when evaluating long-term memory.

Game dialogue and artwork remain the work of their respective rights holders. The repository contains the adapter, reviewed source addresses, checksums and original schematic renderer. The upstream fan projects provide the source data. [Elysia source edition](https://github.com/arda-y/elysia/tree/b17f09b6b5f7da912fe9d30a11d00febf0b2cb14) · [Scribe portrait catalogue](https://disco-elysium-scribe.pages.dev/)

## Scoring and verification

Edition `martinaise-casebook-1` freezes one answer per chapter. Each correct filing earns one of twelve equal shares. Round the completed total once to two decimal places. Incorrect answers advance the case; incomplete trials have no total. Every accepted tool action, including reads, receives a private replay digest. SQLite commits each state change with its receipt. Rejected actions leave both the version and case state unchanged. Provider transcripts and usage belong to the host.

```sh
python -m tasks.s7 --db .claude-manager/resources/s7/game.db --assets .claude-manager/resources/s7 --run runs/s7/first/receipts.sqlite --mode replay
S7_DB=.claude-manager/resources/s7/game.db S7_ASSETS=.claude-manager/resources/s7 S7_TEST_ALL_VOLUMES=1 python -m unittest tasks.s7.tests.test_campaign -v
```

Controls cover complete and incorrect filings, stale writes, early access attempts, image transport over MCP, source coverage, a fresh-process replay and a partial session. The blinded Ark casebook trials are indexed in `rollout/s7/README.md`.

The host-side candidate bank in `tasks/s7/questions.py` provides twelve English choice-and-fill forms and deterministic evidence grading for the planned longitudinal edition. Run `python -m unittest tasks.s7.tests.test_questions -v` for its controls. Set `S7_DB` to the pinned database to audit source addresses and chapter availability. The casebook-1 player and its frozen scores keep their original format.

## Blinded Ark trial

Run `python -m tasks.s7.formal rollout/s7/ark-flash/NEW-RUN --assets .claude-manager/resources/s7` from the repository root. The host reads the credential from a hidden prompt or `ARK_API_KEY`. New trials use text-seat instruction edition 3 with a chapter-local work brief and transcript consultation directions. A fresh Claude Code profile receives only the investigation tool, and the MCP boundary withholds the final score. The loopback adapter uses the fixed DeepSeek 4.1 Flash Ark deployment with thinking disabled. Claude Code retains native state, including compactions. The adapter is text-only: a PNG can reach the CLI while its upstream representation is an image placeholder. Treat the resulting run as text-only for perception claims.

Run `python -m tasks.s7.audit RUN --assets .claude-manager/resources/s7` to audit its private provider exchanges and native events, reconcile accepted tool calls, verify the SQLite replay, and compare original v1 grading with the labelled 1.1 offline format review. The review accepts a small set of chapter-specific aliases (including “eight” and “Precinct 57”) and keeps the frozen submission intact. The trial measures the published casebook-1 questions.
