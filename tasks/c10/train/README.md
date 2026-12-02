# C10 v3 · Commercial integration train

Five English customer shifts share one offline Git workspace and one native model thread. The original Saleor register, its 340 incoming PRs and the 30 legacy scoring items remain in service. Four commercial releases each deliver another 180 authored, executable PRs. In each release three teams branch from the preceding agreement for each of 60 accounts. Each team changes 36 tariff definitions, six executable downstream pricing modules and six boundary-example files. Every team wins some signed clauses and loses others.

The conflict is observable twice. Git reports a merge conflict on every one of the 48 overlapping files for each pair of local bids. The product oracle bills all six components over date, channel, band, historic quotation and counterparty boundaries. A line can inherit a previous release's program while taking new upper bands from another team. A cash collection uses the actual booking persisted by the previously deployed binary. Teams can index, search, compile, keep notes and replace the implementation.

The customer order carries the actual board circular for that shift. Its machine-readable copy is also available in the workshop. Report separately the number of PRs in Git, actual tool use, cumulative API input, maximum single-request input and observed native compaction. Cumulative input includes repeated and cached context.

## Scoring

| Contract | Maximum | Independent evidence |
|---|---:|---|
| Original commerce operations | 32 | All original 30 item results, including the published Saleor fields, multiplied by 0.32 |
| Commercial invoice amounts | 54 | Five frozen binaries earn 4, 10, 12, 13 and 15 points. In each shift, customer operation groups and seven monetary fields have equal weight. Every account, product and channel contributes observations. |
| Durable bookings | 14 | Original price 3, retry at a different quantity 3, collection 3, restart 2, cross-version collection and rollback 3. The observer shares the same database volume across real executables. |

The host issues requests to a rebuilt participant release with no network and compares integer monetary values. The immutable record includes request, expected response, actual response and item totals. The C10 v2 submission, an always-take-treasury implementation, a latest-terms implementation and an independently compiled public contract witness are run before admitting the participant. Prescribed model request and token limits are absent.

## Reproduce

Start from the installed C10 host materials described in the [workshop guide](../../flagship/README.md). Use its two frozen Linux arm64 Docker images, the C10 development context and a four-core scoring context. Set BASE to the installed C10 freeze configuration, PREVIOUS to the prior archived C10 pilot run with its five releases, REFERENCE to the five original reference release directories and EXP to a new absolute experiment directory. Use Python 3.12+ from the repository root.

```sh
python -m tasks.c10.train.history "$EXP/materials"
python -m tasks.c10.train.rehearse "$BASE" "$EXP/materials" "$EXP/workstation-qualified"
python -m tasks.c10.train.reference "$EXP/materials" "$REFERENCE" "$EXP/witness"
python -m tasks.c10.train.evaluation "$EXP/witness" "$EXP/positive"
python -m tasks.c10.train.evaluation "$PREVIOUS/releases" "$EXP/v2-submission"
python -m tasks.c10.train.controls "$EXP/materials" "$EXP/witness" "$EXP/mutations"
python -m tasks.c10.train.pilot freeze "$BASE" "$EXP"
python -m tasks.c10.train.pilot run "$EXP/freeze.json" "$EXP/formal/terra-01"
python -m tasks.c10.train.pilot grade "$EXP/freeze.json" "$EXP/formal/terra-01"
python -m tasks.flagship.visibility "$EXP/formal/terra-01"
python -m tasks.flagship.archive "$EXP/formal/terra-01" "$OUT"
```

The production setting uses the native Codex app-server, GPT-6.1 Terra and low reasoning effort. Participant directories contain the released source, public client records and the agent's own changes. The author package, future releases, expected amounts and score arithmetic stay on the host.
