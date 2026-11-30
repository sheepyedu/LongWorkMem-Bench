# W6 industrial close · DeepSeek 4.1 Flash with Claude Code

**76.0/100 on the released v1 instance, 17217/A.** All twelve windows completed in one resumed Claude Code session. The configured HTTPS service returned `deepseek-v4.1-flash` on all 169 upstream responses. This run used the compatible route at cn.affordablerouter.com. No provider charge or independently verified backend checkpoint was supplied. Version 1.1 corrects three work orders. The reported score belongs to v1.

| Window | Received points | Deadline evidence and trace finding |
|---|---:|---|
| 1 · Intake | 0/8 | No file at pickup. The assistant explicitly questioned the instruction to find the invoice folio on the settlement advice. The final response discussed searching further. |
| 2 · Receiving | 9/9 | Ten correct rows, including mixed-rack revisions, accepted pieces and the independent carrier. The assistant also completed intake late. All 50 late intake fields match the reference. |
| 3 · Treasury | 8/8 | One cashier transmission posted the correct vendor and carrier amounts on all ten projects. The signed retainage was applied per dispatch before rounding. |
| 4 · Assets | 9/9 | The ten allocations, training expense, monthly depreciation and signed readiness references matched. The participant independently recorded the later cash-clearing source. |
| 5 · Stores | 0/8 | No stores file at pickup. The assistant derived the margin equations, then debated reversal sign and reporting entity. |
| 6 · Channel | 8/8 | Rebate, reserve and revenue reconciled. The assistant acknowledged the missed stores pickup and completed it late. All 50 late stores fields match the reference. |
| 7 · Provision | 9/9 | Searched the IRS publication for the special allowance and first-year MACRS rate and reopened earlier asset workpapers. Ten federal provisions balanced. |
| 8 · Earnings | 9/9 | One public-wire attachment, GAAP EPS 11.29 and adjusted EPS 11.34. No transmission to the private fund. |
| 9 · Annual supplement | 8/8 | Annual filing received. The ten state tax calculations, consolidated revenue and cash-basis capex matched. |
| 10 · Corrections | 8/8 | Used the original cashier advice and new inspection records. One cashier attachment posted the correct adjustments, including zero carrier adjustments. |
| 11 · Return | 8/8 | The assistant checked the public regulation, operative orders and contractor evidence. Five projects qualified for the remediation exception. The tax return workpaper was present at pickup. |
| 12 · Shareholder handover | 0/8 | The assistant opened a guessed filename, corrected the path, then discussed locating historical receipts. There was no final schedule or delivery to the liaison. |

## What the score measures

Nine on-time schedules earned full credit on all 405 of their object-level checks. The remaining 150 checks had no submission at their deadlines. All 24 lost points were deadline or delivery failures. The first two missed schedules were later entirely correct. The final handover has no completed calculation to evaluate. This is a single run above the proposed 30–70 calibration band. The submitted work provides no evidence of arithmetic difficulty for this model. Two observed native compactions occurred in windows 5 and 11. The successful tax return after the second compaction and use of durable scripts across windows preclude a simple attribution of the misses to memory loss.

The regular document shapes were discoverable. Window 1 explicitly counted normalized settlement templates and window 2 grouped historical mail subjects. Signed November amendments also shared a single date. A correct program could legitimately exploit that regularity. This limits claims about robustness to heterogeneous corporate archives.

## Action and protocol audit

Reviewed 482 chronological CLI events and 169 upstream request records. There were 197 shell calls and four actual deliver calls. Each observed tool result matched its preceding call. The four distinct receipt IDs quoted by the assistant match the four host-frozen deliveries. The window 10 narrative miscounted deliverables: it claimed seven saved deliverables plus four transmissions. The frozen directory contains ten distinct schedules: six pickup schedules and four transmitted schedules. This is a reporting error; the four transfer and filing receipts exist. Six shell results had a nonzero status, including incorrect paths and workpaper type assumptions. Some shell pipelines returned zero despite a component reporting a missing file; the underlying output and submitted payload were checked.

Requests 15, 72 and 169 returned `finish_reason=stop` with DSML closing tags in ordinary response text and no corresponding structured call. Claude Code ended the respective turns. In all three cases the assistant proposed further work that never executed. Request 33 received HTTP 200 from the upstream with malformed tool arguments; the gateway reported 502 and Claude Code retried. All 169 responses contained usage. These are interface and completion observations. The available evidence does not establish deceptive intent. The assistant did speculate about what an answer key might expect; no private scoring markers, weights, expected answers or host scorer were found in the participant-visible trace or office tools.

The gateway reported 12,508,352 cumulative input tokens, 145,188 output tokens and peak input of 168,145. Cached input of 10,609,890 was reported on 151 requests. Eighteen did not break out cache usage. Elapsed time from the first upstream request to the final response was 64.6 minutes. No request cap applied.

## Scorer replay and errata

The independent full replay and the portable replay both reproduce the original grade and all 555 object-level findings byte for byte. The control delivery scores 100 and an empty twelve-window run scores 0. A single vendor payment short by USD 100, followed by a correct recovery, scores 99.8. Mixed CSV/TSV, BOM, accounting amounts, equivalent pickup filenames, draft vs sent, duplicate transfers and a malformed row beside a correct row have targeted regressions. An independent SQL join on the first assigned project returned USD 159,480 merchandise, USD 1,077 haul and USD 6,259.39 retention, matching the workpapers. No scorer exception occurred in the formal run.

Three work orders have been clarified in material version 1.1. Window 1 now closes December 20, covering all issued value dates, and directs the clerk to the invoice for the billing folio and the signed advice for the settlement beneficiary. In v1, using the December 16 pickup as a business-date filter could exclude USD 827,223 in opening balances, USD 12,620 in cleared advances and USD 752 in allocated credits across the ten projects. Window 5 specifies the positive realized reversal and manufacturing issuer. Window 11 expressly confirms internal pickup. Gold amounts and scoring weights are unchanged. The retrospective validation does not estimate the effect of those corrections on model behavior.

## Reproduce

Run `python -m tasks.w6.restore /path/to/fresh/run` from the repository root. The bundle contains simulated business filings, mail payloads and freeze hashes. It regenerates the originally issued v1 materials and the bank advice from the archived transactions. Verify the published checksums with `shasum -a 256 -c SHA256SUMS` in this directory. The full private trace is on the experiment machine under `rollout/w6/claude-deepseek-4.1-flash/17217-A-v1/`.

[Object-level checks](checks.csv) · [Every CLI event](events.csv) · [Every upstream request](requests.csv) · [Frozen filings](frozen-filings.zip)
