# W16 · FedProcure 2.2 across twelve releases

The long edition continues the five-lot source-selection exercise through receipt adjudication, real commercial elections, a scope amendment, an initial award, protest notices, and a scoped corrective award. It retains the original local native relay, workbench, and signed journal. The archived five-release task still replays from its own edition.

Early filings decide which proposal versions, price rights, and qualifications can be used later. Lock and phased are both published negotiation schedules. Their economic consequences are different after AM-04. Partial changes preserve unrelated offers and orders. Real responses to incorrect or changed earlier decisions are possible through late effective records and authorized remedies. Costs and missed suspension obligations accumulate under the published exercise terms.

The public archive is built from a pinned procurement variant and public source snapshots. It includes 9,647 exhibits with current, superseded, corroborating and comparative records in eight directories. Each participant sees the currently released material and its own signed decisions. Indexes carry identifiers, paths, sources and dates. Current bid versions and effective allocations must be reconstructed from the dated record. The manifest, source bundle and deterministic evaluator stay with the trusted controller.

## Production build

Use the W16 system-disk workbench Docker image and dependencies described in the [five-window build instructions](../README.md). The native launch requires the exact sealed Codex executable, Claude Code executable, model catalogue and image.

```bash
mkdir -p runs/w16-long
python3 -m tasks.w16.long.materials runs/w16-long/case
W16_LONG_CASE="$PWD/runs/w16-long/case" python3 -m unittest discover -s tasks/w16/long/tests -v
python3 -m tasks.w16.long.controls runs/w16-long/controls.json
```

Refresh public originals with `tasks.w16.long.sources`, passing a frozen Title 48 GovInfo XML and a system-disk scratch directory. The builder consumes the checked-in snapshot. It binds all source checksums before rendering. The [market source lock](data/source-lock.json) records requests and capture digests. The historical legal library shared with the original edition and the expanded statutes keep their federal source identifiers.

## Native preflight and one paired comparison

```bash
for mode in continuous reset; do
  python3 -m tasks.w16.long.preflight codex runs/w16-long/case "$W16_CODEX" \
    "runs/w16-long/fixture-codex-$mode" --mode "$mode" --catalog "$W16_TERRA_CATALOG" --exercise-restart
  python3 -m tasks.w16.long.preflight claude runs/w16-long/case "$W16_CLAUDE" \
    "runs/w16-long/fixture-claude-$mode" --mode "$mode" --exercise-restart
done

python3 -m tasks.w16.long.acceptance runs/w16-long/case runs/w16-long/acceptance.json runs/w16-long/checks \
  runs/w16-long/fixture-codex-continuous runs/w16-long/fixture-codex-reset \
  runs/w16-long/fixture-claude-continuous runs/w16-long/fixture-claude-reset

python3 -m tasks.w16.long.campaign runs/w16-long/case runs/w16-long/acceptance.json runs/w16-long/live \
  --codex "$W16_CODEX" --claude "$W16_CLAUDE" --catalog "$W16_TERRA_CATALOG" --private-input
```

The local fixtures run actual client executables with a synthetic wire transport and verify the entire twelve-window sequence in each of the four conditions. Each fixture handles a planned interruption before the sixth window. The continuous production comparison uses one native session per family. Each client retains its full 400,000 configured context with automatic compaction beginning around 215,000 tokens. Older files, submissions, and written handover remain available. Recovery keeps the completed receipts and resumes the same native session.

Use the trusted host to replay raw run folders with `tasks.w16.long.score.score_run` and `tasks.w16.long.native.audit`. The report inspects the native, office and provider line streams and replays signed history. Provider input and output usage is recorded as reported, with cache hits identified as a subset. Source references in the business prose support audit. Credit is tied to admitted versions, notices, operative commercial and scope actions, and funded results.

The release archive pairs the 2.2 material with the original 2.1 continuous runs. Evaluator 2.7 replays both historical journals against the contemporaneous record. The archive includes the full published case, the historical material needed to recover exactly what the participants received, and the request counts and digests for the retained records. [Paired runs and offline replay](../../../rollout/w16/)
