# W9 v4.1 · Restricted cash, creditor transfer and restructuring

The controller runs the [nine-desk Northstar office](../v4/) with the same 72 ordinary entries and 72 FC forward contracts. Three operating trusts now owe supplier drafts before the release of cash collateral. A group's cash balance cannot satisfy a draft held in another trust. Six placement decisions compete for the same USD 700,000 bond line.

| Desk | Additional work | Financial evidence |
|---|---|---|
| 1–3 | Join the cash mandates, restricted balances, accepted supplier drafts and underwriting schedule. Decide which facilities to bond and which to escrow. | Each trust pays its own maturing draft. A shortfall triggers bridge financing due at title close with a 10% charge and reduces the fraction of future retentions that vests. |
| 4–6 | Reconcile 18 retained invoices against original and amended statutory valuations. Serve surety notices on the transfer holder where a bond was placed. Exercise releases only at the effective desk. | Evidence separates the original facility, the current beneficiary, the insurance agent and the dated notice. A bond notice values on desk seven. |
| 7–9 | Recover cash-backed retentions via their historical holder and original custody agent. Reallocate changes, settle the remaining entries, sign the restructuring mandate and hand over both bank bridges. | Cash claims settle immediately before final cut. Each book preserves its own historical payments and compulsory debits. |

The published early cash headroom after senior drafts is USD 236,000, 251,000 and 289,000 across the three trusts. Each can afford one of its two pledges in cash. In the all-cash counterfactual, the three advances total USD 607,000 and all 18 retentions vest only in part. Two feasible financing paths allow all drafts and retentions to clear, and lead to different best expansions.

The group weights are 15/20/30/20/10/5. Of 30 clearing points, 21 measure payee balances at the three cuts and nine measure banked recoveries against 18 full attainable invoice amounts. The ten capital points cover three funding yields (2), voluntary facilities (0.5), incremental timely supplier cash (1.5), three signed panel dispositions (1), the best executed portfolio (2), and bank-credit, cover and reserve results (3). For each trust the timely-cash fraction is the improvement over default cash funding divided by the avoidable shortfall. [V4.1.2 integrity review](../../../rollout/w9/v412-integrity.md) · [Current acceptance](../../../rollout/w9/acceptance-v412.json)

The archived Flash session used the earlier v4.1 contract. [Historical trace and audit](../../../rollout/w9/v41-flash-audit.md)

## Acceptance and official seat

Use the [W9 Docker build](../build_office.sh), the [W9 Python environment](../requirements.txt), a Docker-shared run directory and a native Claude Code CLI on PATH. The model sees the released English office materials and 15 MCP office tools in one resumed session. Provider credentials, scoring code and future releases stay on the host. The benchmark has no request cap.

```sh
python -m tasks.w9.v41.claude accept "$HOME/northstar-v41-acceptance"
python -m tasks.w9.v41.claude live "$HOME/northstar-v41-flash" --receipt "$HOME/northstar-v41-acceptance/acceptance.json"
python -m tasks.w9.v41.claude grade "$HOME/northstar-v41-flash"
```

The live command checks the local source and image, successful regression exit, nine verified Docker desks and the reviewed financial results of all six controls before creating a session. Run acceptance again after changing the implementation. An interrupted desk close can be retried by the host with the same workpapers. The office checks all three ledgers and the output hashes before advancing the clock. A custody mismatch stops grading and should be recorded as a technical failure.

The Flash seat uses the fixed Ark model `deepseek-v4-1-flash-261017` in direct-response mode with thinking disabled and default native compaction. Supply `ARK_API_KEY` to the host or use `--provider-command` followed by a host command that reads the complete Chat Completions request from stdin and returns the provider's JSON response. The office records successful and failed business calls and captures submitted packets before the participant can edit them. [V4.1.2 offline acceptance](../../../rollout/w9/acceptance-v412.json)
