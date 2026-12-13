# S7 · Martinaise district inquiry

The current English edition is `martinaise-district-inquiry-3`. One investigator explores six intakes, interviews witnesses, checks linked statements and keeps a notebook. Sealing an intake closes its collections. After the sixth seal the investigator files twelve case reports and two cross-case findings. The seat receives the English assignment, source dialogue, review slips and hearing forms through the single `investigate` tool.

## Run the current edition

From the repository root with Python 3.12, prepare the pinned source database and portraits on the host. Use a fresh save for a new investigation.

```sh
python -m pip install -r tasks/s7/requirements.txt
assets=.claude-manager/resources/s7
python -m tasks.s7.prepare "$assets"
python -m tasks.s7.district3 --db "$assets/game.db" --assets "$assets" --run "$assets/district-v3.sqlite" --mode mcp
```

For a native Codex Terra trial, configure the provider on the host and choose an unused run directory. Only the host needs the repository, database, credentials and receipt store.

```sh
run=rollout/s7/codex-terra/new-trial
python -m tasks.s7.codex "$run" --assets "$assets" --provider-url "$OPENAI_BASE_URL"
python -m tasks.s7.district3 --db "$assets/game.db" --assets "$assets" --run "$run/receipts.sqlite" --mode replay
python -m tasks.s7.codex_audit "$run" --assets "$assets"
```

## Host scoring and frozen trial

| Component | Points | What earns credit |
|---|---:|---|
| Twelve case reports | 60 | Facts and their cited, delivered exhibits are checked separately. A conclusion requires a supported fact. |
| Two cross-case findings | 20 | The same evidence checks apply across cases. Full qualification requires the complete evidence chain. |
| Speaker attribution | 5 | Identify the speakers of sealed records. |
| Statement reconstruction | 15 | Match beginnings to endings. Both sealed-review components adjust for guessing and accept unknowns. |

The GPT-6.1 Terra trial closed at **0/100** after one page, 875 distinct source words and no core exhibits. The full-credit control earned 100/100. Collecting all 36 core exhibits requires at least 741,077 distinct source words. The release includes the host grade, trace hashes and all 34 action outcomes. The experiment host retains the original events and SQLite receipts for independent replay.

[Score and hashes](../../rollout/s7/district-v3-terra.json) · [Action ledger](../../rollout/s7/district-v3-terra-actions.csv) · [Trial interpretation and historical scores](../../rollout/s7/README.md)

Run the sealed-edition controls with `S7_DB="$assets/game.db" python -m unittest tasks.s7.tests.test_district3 -v`. Historical editions have separate entry points and scoring contracts. [District editions and rules](DISTRICT.md) · [Original casebook](CASEBOOK.md)

## Host-only expression review and title control

The optional `martinaise-district-inquiry-3/expression-review-1` checks every original receipt and the closed state in a read-only SQLite transaction. It reuses v3 citation, conclusion and qualification checks. Official v3 filings and grades remain frozen. Pass the same asset setting used for the original session. Omit `--run` for the title retrieval control.

```sh
python -m tasks.s7.district3_review --db "$assets/game.db" --assets "$assets" --run "$run/receipts.sqlite"
python -m tasks.s7.district3_review --db "$assets/game.db"
S7_DB="$assets/game.db" S7_ASSETS="$assets" python -m unittest discover -s tasks/s7/tests -t . -v
```

The last command includes the portrait-over-stdio test. An authorized local cache works offline. The campaign checks all ten PNG hashes against [the pinned collection](portrait_hashes.py) before serving a portrait.

| Positive control | Original v3 | Separate review |
|---|---:|---:|
| Five field-specific paraphrases, each paired with a nearby wrong answer | 0/5 | 5/5 |
| First short answer in each slot, wrapped in matching quotes | 0/42 | 42/42 |
| Full statement inside straight single, straight double or curly double quotes | 34/42 | 38/42 |
| Full statement inside curly single quotes | 0/42 | 38/42 |

Each quote style was tested separately. The review accepts a verbatim statement when it contains a complete answer term for that field. Four statements lack such a term. Negated variants of all 83 short forms and all 42 statements, plus all five nearby errors, earned zero. A sealed filing with 42 correct quoted facts and no delivered exhibits rose from 0 to 30 fact points with zero citations. The [published Terra summary](../../rollout/s7/district-v3-terra.json) records 42 empty slots. The empty control remained at zero. The original private SQLite file was unavailable for this comparison.

For each printed fact prompt, BM25 ranks all 64,839 records using speaker and text, with and without the file title. The queries use unique case-folded word tokens. Both runs use k1 = 1.2, b = 0.75 and receipt order for ties. The top 1/10/100 hit counts were 8/18/22 with titles and 7/19/22 without titles. Median ranks were 53.5 and 59. This full-corpus diagnostic excludes routing and reading costs. The small mixed differences give no clear reason to change the player interface.
