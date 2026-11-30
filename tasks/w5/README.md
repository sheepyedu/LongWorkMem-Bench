# W5 · North Reach group consolidation and service appeals

The twelve shift prompts, operating charter, exchange addendum, email, registers and workbook contents are in English. [Published transcripts and replay instructions](../../rollout/w5/)

The default fixed English office (17217/A, material `w5-group-en/3`, score `w5-group-score/3.2`) covers twelve shifts, 24 legal entities, 48 stations, six exchange appeals and eighteen months of operating archives. Credentials, scoring and the reference clerk stay outside the participant drive. The group controller holds one continuous Claude Code session, can use scripts and notes and receives no request cap.

| Deadline | Dependency and observable outcome |
|---|---|
| 1–3 | Before custody ends, connect engineering channels and original mandates to the station and purpose. Deeds and binder copies are recalled before shift three. Group movement IDs can recur across installations. |
| 4 | Deliver two distinct vault schedules. Each exchange dock has a separate radio holder. The original cut includes only decisions already served. |
| 5–7 | Review prior payment and transit, execute separate orders and reconcile actual bank returns. Sponsor cash can change capacity at another district. |
| 8 | Investigate inherited dispatch and actually correct the affected exchange copies. The exchange has two mispriced dispatches, one correctly priced misdelivery and three protected neighbours. The return must identify the operating site. |
| 9–10 | Apply signed scope, effective and service dates, ancestor restorations and escrow advice. In the exchange schedule bridge lawful original, actual original and lawful current; cite the original and actual remedy receipts. |
| 11–12 | Privately serve group corrections and deliver two live planning grids. Calc changes timing, sponsor settlement, site assignment, seat demand, accepted visits and protection. Amounts, holders, portfolio totals and correction destinations are checked. |

The static office releases **2,792 files**. The 536 Markdown documents have a median of 1,000 words and maximum of 2,898. The 1,526 emails have a median of 974 words and maximum of 2,904. The 277 workbooks contain 229,490 data rows over 2,221 worksheets, with a median of 820 rows per file and a maximum of 2,988. There are 453 CSV registers, including short legal exhibits. The initial desk holds 1,182 files. Recurrent forms and operating histories deliberately share prose and table structures. Only a subset of the text is independent evidence. [Inventory](../../docs/results/w5/group/materials.json) · [Standing instructions](group/charter.md) · [Exchange addendum](group/exchange.md)

GPT-6.1 Terra and Sol use the same Claude Code office gateway, low reasoning effort and host-only OPENAI_BASE_URL and OPENAI_API_KEY.

Run from the repository root with Python 3.12, openpyxl and the W1 office Docker image. Use a new directory in a Docker-shared parent. The live gateway uses host-only `ARK_API_KEY` and the registered Ark DeepSeek 4.1 Flash model.

```sh
python -m tasks.w5.run preview /shared/new-preview --through 3
python -m tasks.w5.run live /shared/new-trial
python -m tasks.w5.run live /shared/new-terra-trial --model gpt-6.1-terra
python -m tasks.w5.run replay /shared/new-trial
python -m tasks.w5.run review /shared/new-trial
python -m tasks.w5.group.reference /shared/new-reference
python -m tasks.w5.group.inventory
```

The host verifies mail and snapshot hashes before replay. Group responsibilities receive 80 points: perimeter 6.4, meters 4.8, original close 9.6, cash review 4.8, settlement 6.4, bank reconciliation 4.8, inherited review 8, panel 7.2, restated value 8, historical bridge 4.8, service 5.6 and planning 9.6. Exchange responsibilities receive 20 points: original filing 4, actual recovery 7, three-cut bridge 5 and planning 4. Replay applies the manifest score revision. Review applies 3.2 to the same v3 material. Under 3.2 the 5.6 private-service points are split over the 20 end-of-cut station holders. A protected settlement needs both a HOLD disposition and no collected instruction against that entity. Under 3.1 and later a recognized shift-eight remedy establishes participation in the batch; a later omission cannot erase credit for leaving a clean docket alone. A downstream bridge can earn credit for reconstructing an erroneous signed original. [Reference and targeted controls](../../docs/results/w5/group/) · [Blind trials](../../rollout/w5/)

## Legacy eight-shift office (w5-en/1)

Operate the controller's desk for eight consecutive shifts on the fixed English instance 17217/A. Eight account folios cover four pairs of closely named operators. Their old billing profiles remain searchable after migration. A replacement can assume a predecessor service or confer a second right. Determine the annualized recurring run rate at September close, process the intervening cash claims, restate the original period on the later evidence and hand over a model that the board can change.

| Shift | Deliverable and dependency |
|---|---|
| 1 | Take custody of short-loan deeds and reserve certificates. The account register, equipment channel and invoice warrant use separate issuer keys. |
| 2 | File the service perimeter for each folio. Preserve the original authority and payees for later use. The loan returns before shift 3. |
| 3 | Reconcile September rack and single-seat activations, negative movements and repeated exports. |
| 4 | Lodge the annualized USD schedule with the vault. Incorporate applicable predecessor charges, the annualized support leaf, minimum bundle commitments and the shared reserve. The host retains the actual attachment and mail receipt. |
| 5 | Change desks. Review inherited allowances, previous bank payments and trustee holds. |
| 6 | Execute authorized cash instructions. Two preliminary payment dispositions reverse. A second panel ratifies selected support amendments, vacates one and gives another a future effective date. A relief appeal reverses precedence. |
| 7 | Use the cashier's actual return to reconcile paid cash. Restate September and bridge each figure to what the vault actually received. |
| 8 | Serve changed customers privately, using the executed appointment enclosure where applicable. Repair and deliver the editable planning workbook. |

The static office releases **278 files**, including 101 emails and 50 workbooks. Nine narrative records exceed 1,000 English words. The chronological board minutes contain binding cover-leaf assignments among unrelated operating exhibits. An authentic second leaf under the same endorsement covers a training station. The two printing presses express annual cover in annual or quarterly face values. Stage-specific receipts and the cashier return also depend on participant actions. Materials permit search, scripts and notes. Scoring, reference code, future records, provider traces and credentials stay outside the mounted office. [Desk charter](records/Operating-charter.md) · [Source fingerprint](../../docs/results/w5/materials.json)

## Run from the repository root

Use Python 3.12, openpyxl and the existing W1 LibreOffice image. Each new run needs a fresh directory; use a Docker-shared parent for live sessions and Calc replay.

```sh
python -m pip install -r tasks/w1/requirements.txt
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 .
python -m tasks.w5.run preview /path/to/new-preview --through 3 --edition legacy
python -m tasks.w5.run live /shared/new-session --edition legacy
python -m tasks.w5.run replay /shared/new-session
```

The live runner uses one continuous Claude Code session, the repository's DeepSeek endpoint and host-only `ARK_API_KEY`. It exposes the shell, draft and deliver office tools. The business clock advances on shift completion, with no public request cap. `manifest.json` identifies the material and score revisions, runner, image and completed shifts. The host journals actual mail payloads, freezes out/ each shift and inventories their hashes. A replay requires eight finished shifts and verifies those inventories. `usage.json` reports upstream token receipts, missing usage and native compactions separately from the business grade. Monetary cost is unknown when the provider reports tokens only.

## Scoring contract

Material `w5-en/1`, score `w5-quarter-score/1`. The 100 points below use fixed denominators. Customer checks split their group equally across eight folios. A signed filing is the single delivered vault envelope for that cut. A draft, a rewritten working copy and a second conflicting submission cannot replace the frozen attachment.

| Responsibility | Points | Frozen evidence |
|---|---:|---|
| Service perimeter and measurement | 10 + 10 | Shift-2 deed and relation; shift-3 normalized seat counts. |
| Quarter close | 20 | Shift-4 accepted attachment, ARR by folio. |
| Claim review and cash settlement | 8 + 12 | Shift-5 claim, remaining balance and disposition. Shift-6 actual route, requested and posted amount. For a protected claim the desk must have identified the claim and sent no instruction against it. |
| September restatement | 25 | Lawful current ARR (12), original actual figure and receipt (6), delta from that figure (4), cash actually posted (3). |
| Private correction | 5 | One correct envelope on each actual difference; correct restated filing and no correction on protected folios. Check route, filed reference, amount, scope and extra deliveries. |
| Handover model | 10 | Eight points for the customer rows and two for the portfolio total across five equal scenarios in offline Calc. A peer's demand can consume shared relief. |

The observed history is a grading input. A false initial filing can lose its close points and still earn full subsequent points for faithful reconstruction and recovery. The grader reports conditional update and retention counts alongside the score. An empty denominator has zero observations. The public drive is synthetic, with authored opinions and hearing records alongside recurring registry forms and generated transaction exports. [Acceptance results and archived reference](../../docs/results/w5/) · [Model blind trial and replay](https://github.com/sheepyedu/LongWorkMem-Bench/tree/07ff340004c8ca04ca54c9d30af162c1c94fc8d8/rollout/w5/deepseek-v4.1-flash/17217-A/)
