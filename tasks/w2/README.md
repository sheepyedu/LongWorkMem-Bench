# W2 · Tender clarifications, bidder rights and award handover

The current default is **Performance Clearing (edition 6)**. Ten shifts retain the bonded tender and satellite orders and extend them into tax assessment, shared collateral, limited assignment and actual recovery. Run either command below for edition 6, or add `--edition 5` to the live runner for the earlier eight-shift instance. [Performance clearing and scoring](performance/)

The earlier instance is **East Quay Tender and Satellite Commissions**, an eight-shift English procurement session (material revision 5.1, instance 17217/A). Manage the bonded tender and twelve linked port work orders in one continuous conversation. The desk carries earlier signatures, payments and protected quantities into later price, licence and dispatch decisions. Official workbooks must reselect suppliers when the passage or quantity changes.

The office releases 3,084 distinct files with 2,072 emails, 653 Markdown documents, 351 workbooks and 170,425 worksheet data rows. Twenty-four additional loan files identify the original satellite casings and delegated powers, and twelve more record interlock configurations. All three series leave before shift 4. The model may keep its own copies, notes and scripts. Private scores, future releases and actual model credentials remain on the host. The public instance has no request cap.

The edition 5 blind run used the original desk guide. Revision 5.1 clarifies the scope of the concession and the meaning of a mail receipt; it uses the same data and score contract.

[Core operating guide](revisions/guide.md) · [Satellite operations](calloffs/desk.md) · [Scoring contract](scoring.md#satellite-commissions--edition-5) · [Edition 5 results](../../docs/results/w2/satellite/)

From the repository root with Python 3.12, Docker, openpyxl, Claude Code and an authorized host ARK_API_KEY:

```sh
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 .
docker build -f tasks/w2/Tender.Dockerfile -t longworkmem-tender:1 tasks/w2
python -m tasks.w2.pilot /path/on/shared/volume/new-run
python -m tasks.w2.pilot /path/on/shared/volume/new-run --replay
```

Use an existing Docker-shared parent for the new run. Calc runs inside the image. All shift checkpoints retain the submitted out/ tree and exact host journal prefix. Replay checks their digests before applying the frozen W2 score contract. A damaged or absent participant workbook affects only its recalculation component; missing host evidence makes the replay invalid.

[Scoring contract](scoring.md) · [Candidate design and hand-worked sample](../../docs/design/w2/) · [Rollouts](../../rollout/w2/)

Alternatively, use the native Codex app-server with the same instance, business tools and the same releases. The default reasoning effort is low. A Codex login must be available on the host.

```sh
python -m tasks.w2.codex /path/on/shared/volume/new-codex-run --model gpt-6.1-terra --effort low
python -m tasks.w2.evidence publish /path/on/shared/volume/new-codex-run /path/to/new-bundle
python -m tasks.w2.evidence replay /path/to/new-bundle /path/on/shared/volume
```

Codex reports cumulative token totals and native compactions. The published bundle includes per-shift token deltas and the business transcript. Provider request counts are unavailable from this transport.

Select **w2-en/4** with `--edition 4`. A borrowed lifting survey, an archived counterfoil and a later carrier ruling determine the price of the unprotected return journey. The opening figures remain signed. The fee changes the winning pair across adjacent quantities. [Reference prices and verification](../../docs/results/w2/bonded-transit/)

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

Open `work/input/` and `work/inbox/` in the new directory to inspect the released English files, historical emails, mandates and spreadsheets without a provider account. The default preview uses edition 5. Use `--edition 2` to inspect the previous framework scenario. The preview has no participant transactions. In a formal session the desk also retains the agent’s notes and creates receipts strictly from actual business actions. [V3 inventory](../../docs/results/w2/revisions/long-records/materials.json) · [Earlier framework inventory](../../docs/results/w2/framework-materials.json)

The two blind runs used commits `8ce05bc` (original tender) and `88b5d96` (framework). The archived English framework revision is `w2-en/2.1`. It clarifies the net ceiling and register instructions and accepts unambiguous supplier names at filing and issuance. The archived trial predates those repairs. Replace `17217-A` with `framework-17217-A` in the replay command to verify the 496 framework checks. [Side-by-side audit and calibration](../../docs/results/w2/framework.md)
