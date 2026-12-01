# W8 · Meridian customs continuity desk 2.2

One officer manages 60 shipments, 24 inherited liquidations and six bank accounts across 14 English attendances. An early filing changes available reserves and the amount still payable after a later order. The office contains 1,100 files and 80,306 workbook rows. Each attendance releases dated evidence, including correspondence, tariff schedules, inspections, cancellations and bank advices.

## What the officer can verify

| Question | Evidence in the office |
|---|---|
| Can I file now? | The opening brief grants authority to file during the booking window. A request for a later test leaves the current deadline in force. MCU-12 publishes the ordinary rates. |
| Did the form post? | A successful receipt identifies its operation, shipment or case, original reference and attendance. An exact retry returns that receipt, including at year-end. A conflicting reference is declined. |
| Do my own numbers balance? | For supplementary duty, multiply the declared basis by the declared basis-point rate, divide by 10,000 and round half up to cents. Cash plus reserve draw must equal that gross amount. A refusal posts neither duty. The office can still accept a commercially incorrect classification, declared basis or rate. |
| Did a remedy take effect? | Use `read_stream` with `channel="register"`. Cursor zero opens attendance one. Each page contains the officer's signed forms, declined business forms, actual postings and decisions released for that attendance. Consult the next attendance for the determination. An excessive tender can still debit cash. Automatic sweeps need no instruction. |
| What do I report at close? | Match each receipt to the operation and shipment. Report what was actually filed, the position then lawful and the final ordinary principal. Give each notice's final order and reconcile the four supplementary amounts for each bank. |

All materials, filings, receipts, searches and work products persist for the single session. Native Claude Code and Codex can inspect the register. Scoring, expected positions and future decisions remain on the host.

## Scoring

| Outcome | Points |
|---|---:|
| Ordinary filing positions and cash / ordinary recovery | 12 / 7 |
| Supplementary cash / funding convention / participation | 14 / 5 / 5 |
| Opening reserve / correct positive draw / applied grant | 6 / 5 / 6 |
| Current remedy direction / actual settlement | 3 / 9 |
| Migrated remedy direction / actual settlement | 3 / 9 |
| Preserved accounts / final current cash free of enforcement | 4 / 3 |
| Ordinary bridge / working forecast / six-account close | 1 / 2 / 3 |
| Actual filing record / final ordinary principal / final notice orders | 1.5 / 0.75 / 0.75 |

The 906 checks total 100 points. Each of the 60 filing-record checks compares the real receipt owner, operation and filed position. Final principal is checked independently for every shipment, including an enforced collection after an omission. Each of five final notices has separate checks for the recorded stance, ordered amount and disposition. The parser accepts dated tables split across JSON files, numeric equivalents, explicit omissions and field-level conflicts. The designated bridge governs overlapping claims. Unsupported narrative assertions are reported with their evidence. Prose receives no separate penalty.

## Where to find the task

| Path | Contents |
|---|---|
| [release/](release/) | The complete English office in a single verified archive, its checksums and source attribution. |
| [run.py](run.py) and [Dockerfile](Dockerfile) | Install, validate, play and replay the task in the isolated office. |
| [office.py](office.py) and [continuity/](continuity/) | Dated public forms, decision releases, amendments and cash operations. |
| [grade.py](grade.py) and [tests/](tests/) | Host-only grading and regression tests. |

## Install and verify

Use Python 3.12 and Docker. Run from the repository root.

```sh
python -m pip install -r tasks/w8/requirements.txt
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 tasks/w1
docker build -t longworkmem-w8-office:1 tasks/w8
python -m tasks.w8.run install /tmp/w8-22-deck
python -m tasks.w8.run validate /tmp/w8-22-deck /tmp/w8-22-acceptance
```

To run a new seat, choose `claude` or `codex` and supply the validated instance. The Claude Code seat uses DeepSeek Flash through the host gateway. Supply the Ark credential to the host or append `--provider-command COMMAND [ARGS ...]` to use a transport that reads one Chat Completions request from stdin and writes one response to stdout.

```sh
python -m tasks.w8.run claude /tmp/w8-22-deck /tmp/w8-22-run /tmp/w8-22-acceptance/acceptance.json
python -m tasks.w8.run replay /tmp/w8-22-run
python -m tasks.w8.audit_flash /tmp/w8-22-run /tmp/w8-22-audit
```

For a Codex run, use `python -m tasks.w8.audit RUN REPORT --acceptance GATE` to inspect the native trace. [Validation and rollout index](../../rollout/w8/)
