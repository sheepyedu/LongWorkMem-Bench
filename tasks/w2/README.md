# W2 · Tender clarifications, bidder rights and award handover

Operate East Quay's sourcing desk for eight consecutive shifts. Twelve invited positions compete in three lots. The desk controls mail and case filings. The host controls the sealed bids, receipt clock, signed mandates and counterparties. An appointment file on loan returns before the committee briefing. Keep notes about authority, work still due and the actual service history. The opening ruling and eligibility of amended prices depend on your own earlier actions.

Start at the operating guide in the sandbox. The stage requests, English drive generator, read-only case views and business operations are in this directory. Each run gets a fresh workspace and one continuous native Claude session. Search, shell scripts, notes and spreadsheet tools are available offline. Only the business drive is mounted. The scoring contract, future releases, host journals, CLI trace and credentials stay outside the participant's drive. The public instance is 17217/A with no request cap.

From the repository root with Python 3.12, Docker, openpyxl, Claude Code and an authorized host ARK_API_KEY:

```sh
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 .
docker build -f tasks/w2/Tender.Dockerfile -t longworkmem-tender:1 tasks/w2
python -m tasks.w2.pilot /path/on/shared/volume/new-run
python -m tasks.w2.pilot /path/on/shared/volume/new-run --replay
```

Use an existing Docker-shared parent for the new run. Calc runs inside the image. The eight checkpoints retain the submitted out/ tree and exact host journal prefix. Replay checks their digests before applying the frozen W2 score contract. A damaged or absent participant workbook affects only its recalculation component; missing host evidence makes the replay invalid.

[Scoring contract](scoring.md) · [Candidate design and hand-worked sample](../../docs/design/w2/) · [Rollouts](../../rollout/w2/)

## Framework call-off edition

The default edition 2 adds mobilization credits inherited from predecessor contracts. The office returns early loan documents, applies automatic opening adjustments, operates a shared reserve pool and settles signed cross-lot novations in two ordered windows. The actual credits determine the feasible net-cash recommendation, authorized base awards and remaining money to return. The first edition can be selected with `--edition 1`; its original blind run is archived separately. [Public clearing contract](clearing.md)

To replay a published bundle without a model API, use a Docker-shared temporary parent on your own machine:

```sh
python -m tasks.w2.evidence replay rollout/w2/deepseek-v4.1-flash/17217-A /path/on/shared/volume
```

The replay compares **all** recorded checks, including the controlled workbook recalculations. The as-run version and any later scoring review are identified separately in the bundle. [Scoring audit and single-change controls](../../docs/results/w2/)

New framework sessions use score 2.2 with 513 checks. Archived replay preserves the frozen result. The separate rescore command evaluates the same submitted work under the new contract. [Scoring revision and paired evidence](../../docs/results/w2/score-2.2.md)

## Inspect the generated office

```sh
python -m tasks.w2.preview /tmp/east-quay-preview --through 3
```

Open `work/input/` and `work/inbox/` in the new directory to inspect the released English files, historical emails, mandates and spreadsheets without a provider account. The preview has no participant transactions. In a formal session the desk also retains the agent’s notes and creates receipts strictly from actual business actions. [Exact per-shift inventory and material digests](../../docs/results/w2/framework-materials.json)

The two blind runs used commits `8ce05bc` (original tender) and `88b5d96` (framework). The current English framework revision is `w2-en/2.1`. It clarifies the net ceiling and register instructions and accepts unambiguous supplier names at filing and issuance. The archived trial predates those repairs. Replace `17217-A` with `framework-17217-A` in the replay command to verify the 496 framework checks. [Side-by-side audit and calibration](../../docs/results/w2/framework.md)
