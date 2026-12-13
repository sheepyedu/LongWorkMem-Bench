# S11 · Seventh Dawn — Vested Liens

**Edition 6**, public interface revision 2, seed `711031`, Docker image `longworkmem-grayhaven:6.0`. The linked formal trajectory belongs to archived edition 5. [Formal trajectory, score and replay](../../rollout/s11/) · [Design notes in Chinese](DESIGN.zh.md)

One continuous English investigation and dispatch campaign. Four Grayhaven dockets compete for two daily reservations across six seven-day clock cycles. An accepted receipt, a protected beneficiary and a lapsed deadline have different downstream legal effects. The office keeps its register across cycles. No private notebook or injected digest is provided.

| Decision | What can change the result |
|---|---|
| Which two cases to hear | A three-day sitting contains six claims from four dockets. Patents and amendments determine when each may be heard. A past custody election can novate the service paragraphs of two later cases. All future rights within the current sitting are knowable before the first booking. |
| Who and which boat | Named compacts bind one specific bench to one specific mooring. Each lien names a predecessor and a distinct exchange of two sitting labels for open, held, and passed title. Apply the branch as of the requested date, after ordinary exchanges and stays. The same witness or hull cannot serve both counters. |
| Which protest is admissible | The court checks the witness and seal as of the sworn date, the paper form, and the earlier first/last-evidence clause. The two admissible observations express opposite findings. Rival exhibits can use the right name with an inapplicable seal, form or priority. |
| Where the main title goes | The operative deed names its predecessor. The previous actual custody election and the admitted observation select a remedy and station, including scoped remedy riders. An absent predecessor allows the printed fallback. |
| Who protects the adverse interest | The undertaking has a separate clause for open, held and passed titles. Codicils use either title-date or hearing-date eligibility; a different vesting date can govern the actual guarantor and reserve jurisdiction. A valid protection can survive a failed main handover. Certain later novations require both. |
| How to close | Four retrospective opinions specify an as-of date, custody and stipulated finding. Certify the historic principal pair, deed, remedy and beneficiary independently of the latest law. |

Each week has two three-day sittings and a final two-filing sitting. There are **84 filings, 84 operating windows and one closing window**. Every filing has one reservation attempt. Missed cases remain on the record and other eligible cases can continue. The public materials are dated civil instruments, competing claims, depositions and receipts.

## Edition boundary

The default generator now issues two three-deed branches per patent. Each pair at the same depth has identical patch keys and issue dates. The rival root fails a signature, scope or term check on opening day. Both branches have descendants. Public serials and page order are randomized while preserving the printed same-day rules. Folio numbers use an independent permutation. Forged orders in all five shared order books carry real dies from the wrong desks.

The two launchers record the edition and image identity. Replay, review and recorded impact analysis reconstruct the edition from the manifest. Use `make_sources(seed, edition=LEGACY_EDITION)` or `play(seed, edition=LEGACY_EDITION)` for the archived materials and reference policy, with `LEGACY_EDITION` from `tasks.s11.registry`. Historical certificates, source sensitivity and the Flash run refer only to edition 5. Edition 6 has separate score metadata and retains the same rubric and one-attempt rules.

## Reproduce

From the repository root, with Docker and an authenticated native Codex CLI:

```sh
docker build -t longworkmem-grayhaven:6.0 tasks/s11
S11_DOCKER_TEST=1 python -m unittest discover -v -s tasks/s11/tests -t .
python -m tasks.s11.certify
python -m tasks.s11.run rollout/s11/v6/new-run
python -m tasks.s11.audit rollout/s11/v6/new-run
python -m tasks.s11.review rollout/s11/v6/new-run
```

To use native Claude Code with Ark DeepSeek 4.1 Flash, put `claude` on PATH. The host supplies `ARK_API_KEY` or passes a credentialed command accepting Chat Completions JSON on stdin after `--provider-command`. Both harnesses use the same four public tools and fixed case. The published Flash session used Claude Code 2.1.333 at its default per-tool display limit. The measured interface was revision 1. Revision 2 displays the zero-based sitting offset, distinguishes an unknown person, hull or filing, and reminds the player how an evening review seat differs from a commissioned bench. The original trace selects revision 1 automatically for exact replay. The current launcher declares a 250,000-character display allowance on the two read tools, so the native client can return the full opening board inline. The integration test checks the actual next model request against that board. The provider-visible tool schema and game scoring are identical. [Claude Code MCP tool output limits](https://code.claude.com/docs/en/mcp#raise-the-limit-for-a-specific-tool)

```sh
python -m tasks.s11.claude rollout/s11/v6/flash-new
python -m tasks.s11.claude_audit rollout/s11/v6/flash-new
python -m tasks.s11.review rollout/s11/v6/flash-new
```

Use a fresh run directory. The fixed instance uses seed 711031. The native runner selects GPT-6.1 Terra with medium reasoning effort and a 128K native auto-compaction threshold. The seat has `look`, `archive`, `act` and `final_deduction`. The Docker service is offline, read-only and unprivileged. The score, public-input planner, forensic review and counterfactual certificates stay outside the game image. Provider cost and context compression do not affect points.

## Receipt rubric

| Item | Award | Total |
|---|---:|---:|
| Lawful timely reservation, with an eligible linked witness–hull pair | 84 × 0.5 | 42 |
| Accepted main handover | 84 × 0.25 | 21 |
| Entered adverse-interest protection | 84 × 0.25 | 21 |
| Historical opinions | Four × 4 | 16 |

Each opinion assigns 1 point to the governing deed, 1 to the remedy and 0.5 each to the principal witness, hull, guarantor and reserve station. Booking, main transfer and protection have separate event keys. A wrong booked pair cannot deliver; after a lawful booking either evening entry can succeed on its own. A complete main filing or complete protective filing can be submitted alone. Case, spacing, underscore and hyphen variants of civil names are accepted. Numeric groups in a receipt must match. An invalid batch leaves both counters open. File lookup by ticket includes explicit predecessor and novation-party references. Prefix searches cover shared legal books. Lists show the remaining read allowance and failed reads consume none. A truncated campaign is ungraded.

## Validation

The public-source planner independently reconstructs the legal history and enumerates feasible joint plans. The release tests actual Docker settlement, positive and negative component evidence, zero/100 extrema and 30 seeded full-score certificates. For each three-day opening, the certificate enumerates physically lawful current pairs and whether all remaining obligations remain feasible. The paired-history witnesses test receipt-controlled priority, evidence selection and protected jurisdiction through actual seat operations.

`python -m tasks.s11.impact` (optional `tiktoken`) withdraws each issued legal row independently against the reference history; `--run PATH` applies the same method to an audited native path. It freezes earlier receipts and the original deposition trays. The test distinguishes a changed feasible rule or remedy from a changed outcome on the chosen orders. It excludes document-number-only changes, the foundation, manual and retrospective opinions from the row totals. Tokens in a sensitive row are a content-volume measure, not an estimate of irreducible memory.

[Formal run and downloadable evidence](../../rollout/s11/)
