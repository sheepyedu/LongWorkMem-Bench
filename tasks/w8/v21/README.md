# W8 · Meridian customs continuity desk 2.1

One filing officer handles 60 new imports and 24 inherited liquidations across fourteen English attendances. The office contains 1,100 files, 80,306 workbook rows and 30 recorded sessions. The [prior edition](../continuity/) describes the original six estates and the ordinary customs desk. The same ordinary customs ledger, appeals, court timetable and cashier continue in this edition.

| Business change | Participant evidence | What changes downstream |
|---|---|---|
| A named SKU's undertaking activates an entire supplementary banking channel | Opening operating circular and each of six countersigned cash covenants | An entitled shipment of a different SKU can qualify after the grant issues. Ordinary tariff classification keeps its own scope. |
| A signed dispatch selects the corresponding inspection revision | Factory dispatch, independent routing and lab workbooks | Draft lab measurements cannot become a payable sale through a separate latest-version lookup. |
| Dual-signed notices reduce both inspected and produced export units | Four amendment releases, 73 tickets each | Each of the 292 notices changes at least one payable entry on receipt. Earlier declarations retain their original evidence on appeal. |
| Residual funding depends on cash already drawn | Actual prior declarations and dated bank releases | The opening reserve determines the funding base and caps what can be drawn. |
| Each filing now carries its signed calculation | Funding convention, participation, opening reserve, basis and applied rate on the transaction itself | A later review can distinguish a wrong quantity from an independently correct route, grant or reserve balance. |

### Run and verify

Use Python 3.12 with the W8 requirements. Build the same office image from the repository root.

```sh
python -m pip install -r tasks/w8/requirements.txt
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 tasks/w1
docker build -t longworkmem-w8-office:1 tasks/w8
python -m tasks.w8.v21.run install /tmp/w8-office
python -m tasks.w8.v21.run validate /tmp/w8-office /tmp/w8-validation
```

The official Flash seat uses a native Claude Code CLI on PATH, one persistent session ID, the default compaction policy and the fixed Volcengine Ark model `deepseek-v4-1-flash-261017`. The host uses the repository's Anthropic-to-Chat-Completions gateway in direct-response mode. Supply a host credential through the environment or use the optional `--provider-command` followed by a command that takes the complete Chat Completions JSON on stdin and returns the provider response. Authentication remains outside the participant's worksite.

```sh
python -m tasks.w8.v21.claude /tmp/w8-office /tmp/w8-flash /tmp/w8-validation/acceptance.json
python -m tasks.w8.v21.run replay /tmp/w8-flash
PYTHONPATH=. python rollout/w8/audit_flash.py /tmp/w8-flash /tmp/w8-audit
```

Native Codex is supported through `python -m tasks.w8.v21.run codex DECK RUN ACCEPTANCE`. There is no benchmark request cap. The laboratory and petition calendars represent finite business capacity. Fresh runs use empty output directories. Historical 2.0 records remain replayable through the original continuity runner.

### Mechanical grading

| Outcome | Points |
|---|---:|
| Ordinary filing positions and cash | 12 |
| Ordinary recovery and audit orders | 7 |
| Supplementary cash exact to a cent / convention / participation | 14 / 5 / 5 |
| Actual opening reserve / correct positive draws | 6 / 5 |
| Issued channel grant applied to the filed calculation | 6 |
| Timely direction / actual settlement of current cases | 3 / 9 |
| Timely direction / actual settlement of inherited cases | 3 / 9 |
| Protected accounts / final current cash free of enforced collection | 4 / 6 |
| Year-end ordinary bridge, forecast and supplementary close | 6 |

All 771 checks have a fixed denominator. Every perfect-control and blank-control item is tested. A grant check requires actual issue, the correct rate and a gross debit consistent with the signed basis. Directions receive limited independent credit. Cash settlement requires a supported instruction and a reconciled account. The grader uses frozen transactions and actual bank postings. Equivalent monetary representations, renamed tables, identical copies and unrelated attachments are tested separately. Ambiguous unsigned values affect only the disputed fields.

The single-inspection-version control earns 66.00/100. A uniform-allocation clerk earns 69.72807, and a clerk that omits supplementary review earns 70.10. These controls have different failure mechanisms. Model results and complete replay evidence are recorded in the [W8 rollout index](../../../rollout/w8/).

### Tool and score versions in the Flash audit

Both blind sessions received the same signed business documents. The first used the original 2.1 tool adapter. In the second, desk-tools 2.1.1 accepted singular and plural stream names and kept the MCP connection usable after a rejected request. Both runs are reported on cash scorer 2.1.1. It recognizes the forecast by its business interface when the conventional filename contains another workbook. Independently delivered forecasts with conflicting answers are evaluated per scenario cell. The original frozen score and all native evidence are retained for each session.

The published desk-tools 2.1.2 adds explanatory text to two kinds of rejected form. The error identifies the individual shipment or migrated liquidation expected by the cashier, and gives the correct units for participation and basis points. No scoring weight, data row, accepted transaction or cash posting changes. This last message change is tested by chronological replay and native/offline acceptance. The two formal model sessions did not receive that added text.

[Flash audit and complete replay packages](../../../rollout/w8/continuity-v21/)
