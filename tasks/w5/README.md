# W5 · North Reach subscription migration and quarterly restatement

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
python -m tasks.w5.run preview /path/to/new-preview --through 3
python -m tasks.w5.run live /shared/new-session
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

The observed history is a grading input. A false initial filing can lose its close points and still earn full subsequent points for faithful reconstruction and recovery. The grader reports conditional update and retention counts alongside the score. An empty denominator has zero observations. The public drive is synthetic, with authored opinions and hearing records alongside recurring registry forms and generated transaction exports. [Acceptance results and archived reference](../../docs/results/w5/) · [Model blind trial and replay](../../rollout/w5/)
