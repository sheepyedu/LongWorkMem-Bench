# W2 · Tender clarifications, bidder rights and award handover

The default task is **East Quay Tender Revisions and Bonded Transit**, an eight-shift English procurement session (edition 4, instance 17217/A). Place funded reservations, protect accepted quantities through price revisions, recover selected credits and issue an award after the committee reopens one line. Each winner must receive its own signed amount and actual award reference. One continuous Claude Code session operates through an offline Docker drive and transactional portal.

Across the episode the office releases 1,642 distinct files, including 1,208 emails, 279 Markdown documents and 147 workbooks. The workbooks contain 75,493 data rows. All 96 historical terminal workbooks contain current port charges. The twelve positions cover 144 original quotation lines. Fifteen loan documents leave the office before shift 4. Each run preserves the eight output snapshots, immutable journal prefixes, attachments and actual model usage outside the mounted business drive. The public instance has no request cap.

[English operating guide](revisions/guide.md) · [Bonded transit scoring](scoring.md#bonded-transit--edition-4) · [Material inventory](../../docs/results/w2/bonded-transit/materials.json) · [Bonded transit reference and controls](../../docs/results/w2/bonded-transit/)

From the repository root with Python 3.12, Docker, openpyxl, Claude Code and an authorized host ARK_API_KEY:

```sh
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 .
docker build -f tasks/w2/Tender.Dockerfile -t longworkmem-tender:1 tasks/w2
python -m tasks.w2.pilot /path/on/shared/volume/new-run
python -m tasks.w2.pilot /path/on/shared/volume/new-run --replay
```

Use an existing Docker-shared parent for the new run. Calc runs inside the image. The eight checkpoints retain the submitted out/ tree and exact host journal prefix. Replay checks their digests before applying the frozen W2 score contract. A damaged or absent participant workbook affects only its recalculation component; missing host evidence makes the replay invalid.

[Scoring contract](scoring.md) · [Candidate design and hand-worked sample](../../docs/design/w2/) · [Rollouts](../../rollout/w2/)

The default material revision is **w2-en/4**. A borrowed lifting survey, an archived counterfoil and a later carrier ruling determine the price of the unprotected return journey. The opening figures remain signed. The fee changes the winning pair across adjacent quantities. [Reference prices and verification](../../docs/results/w2/bonded-transit/)

Select **w2-en/3.2** with `--edition 3`. A specimen-specific determination supersedes the blanket technical hold, the executed trustee index corrects provisional payees, and a signed referral narrows the pooled award proposal. [Long-record design and verified controls](../../docs/results/w2/revisions/long-records/) · [First revisions trial](../../docs/results/w2/revisions/)

## Framework call-off edition

Select the earlier framework task with `--edition 2`. It adds mobilization credits inherited from predecessor contracts. The office returns early loan documents, applies automatic opening adjustments, operates a shared reserve pool and settles signed cross-lot novations in two ordered windows. The actual credits determine the feasible net-cash recommendation, authorized base awards and remaining money to return. The first edition can be selected with `--edition 1`; its original blind run is archived separately. [Public clearing contract](clearing.md)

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

Open `work/input/` and `work/inbox/` in the new directory to inspect the released English files, historical emails, mandates and spreadsheets without a provider account. The default preview uses edition 4. Use `--edition 2` to inspect the previous framework scenario. The preview has no participant transactions. In a formal session the desk also retains the agent’s notes and creates receipts strictly from actual business actions. [V3 inventory](../../docs/results/w2/revisions/long-records/materials.json) · [Earlier framework inventory](../../docs/results/w2/framework-materials.json)

The two blind runs used commits `8ce05bc` (original tender) and `88b5d96` (framework). The archived English framework revision is `w2-en/2.1`. It clarifies the net ceiling and register instructions and accepts unambiguous supplier names at filing and issuance. The archived trial predates those repairs. Replace `17217-A` with `framework-17217-A` in the replay command to verify the 496 framework checks. [Side-by-side audit and calibration](../../docs/results/w2/framework.md)
