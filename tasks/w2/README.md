# W2 · East Quay tender and performance clearing

**English · 10 user turns · instance 17217/A · material edition 6 · scoring contract 6.1**

Take custody of a procurement file, resolve tender and satellite orders, then settle 36 equipment deliveries across eight shared collateral pools. Later rulings change specific commitments. Close each lot by reconciling the original seller, assignee and revenue accounts against the cash actually posted. The office releases 6,531 files over ten shifts, including 4,376 emails, 1,455 Markdown documents, 687 workbooks and four California regulations. Prompts, tool descriptions, operating manuals and office materials are in English.

| Shifts | Responsibilities |
|---|---|
| 1–4 | Preserve borrowed authorities, reserve inventory, serve notices and establish operative quotations. |
| 5–7 | Open bids, process returns, value eligible positions and prepare the committee workbook. |
| 8 | Execute awards, send private notices and calculate and post the initial delivery settlements. |
| 9–10 | Apply enrolled decisions, allocate shared collateral and execute corrections against actual cash movements. |

[Operating guide](revisions/guide.md) · [Satellite desk](calloffs/desk.md) · [Settlement manual](performance/desk.md) · [Tax library](performance/law/) · [Scoring](scoring.md) · [Frozen rollouts](../../rollout/w2/) · [Comparison and results](../../docs/results/w2/performance/terra-comparison.md)

## Inspect or run

From the repository root, use Python 3.12 with openpyxl installed. Previewing requires no model login. Choose a fresh destination for each preview or live run. The preview reproduces the documents available at the selected shift, including earlier withdrawals.

```sh
python -m tasks.w2.preview /path/to/first-shift --through 1
python -m tasks.w2.preview /path/to/closing-shift --through 10
```

Build the Docker images and choose a host directory shared with Docker. A live Claude Code run requires the host's authorized ARK_API_KEY. A live Codex run uses the host's Codex login. Each command starts one independent ten-shift session. The public instance has no model-request cap.

```sh
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 .
docker build -f tasks/w2/Tender.Dockerfile -t longworkmem-tender:1 tasks/w2
python -m tasks.w2.pilot /shared/new-deepseek-run --edition 6
python -m tasks.w2.codex /shared/new-terra-run --edition 6 --model gpt-6.1-terra --effort low
```

The host freezes the submitted files and the business journal after each shift. The participant can use the six office tools and keep notes or scripts across shifts. The host owns the scorer, reference clerk, future releases and model credentials. The [rollout index](../../rollout/w2/) includes the commands to reproduce both results without making a model call.
