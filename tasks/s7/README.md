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
