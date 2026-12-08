# S1v2 rollout index

## Closed-loop 2.0

Material `s1v2-closedloop-en/2.0`, scorer `s1v2-closedloop-score/2.0`.
The season spans 48 interleaved windows across six districts (4 × 14 teams + 2 × 6 teams = 68 teams) in **one continuous native session**, interacting solely through six pull-based dynamic tools inside isolated networkless Docker (`longworkmem-s1v2:en-v2`). It combines shared finite central lots (`P4`/`F4`/`P1`/`F1`) with `+10`-window qualifier/invitational turnaround, deferred Shift 3 Allocation Charter Amendment taking effect at Shift 6, advance Shift 2/3 desk and badge-clerk closure notices requiring whole-window overflow routing, indirect post-match incident forensics (`serial_band` + `calibration_rack` → `quarantine_lots`), Shift 1–only opening rosters, and 243 multi-channel natural-language messages (`180` operational messages — `20` mixed with gossip — plus `63` / `+35%` pure NPC workplace mystery gossip messages).

All 243 natural-language messages (translated in 4 shards by `Gemini 4 Hydrogen Medium`) passed two independent full-bank blind back-translation audits in an isolated zero-truth worktree (`Claude Sonnet 5.5 Medium` `243/243`, `GPT-6.1 Terra Medium` `243/243`, zero ambiguity flags or rewrites). [Task and scorer](../../tasks/s1v2/) · [Sanitized 2.0 summary and digests](v2-validation-summary.json)

### Host calibration baselines (`s1v2-closedloop-score/2.0`)

| Policy | Total / 100 | Notes |
|---|---:|---|
| `oracle` | **100.000** | Read-gated public-tool host semantic baseline |
| `early_mistake_cascade` | **98.482** | 3 avoidable early premium upgrades (`≤ W20`): direct loss `0.833333` → total loss `1.517857` (**`1.821428×`** downstream cascade amplification) |
| `ignore_warehouse` | **91.166** | Ignores dated warehouse slips |
| `ignore_drafts` | **91.083** | Ignores value-omitted `approve_ref_only` draft references |
| `no_lot_forensics` | **87.857** | Never quarantines incident-exposed lots (14 unsafe dispatches) |
| `verify_all` | **85.449** | Exhausts 2/window verify cap indiscriminately (`5` TP / `225` FP) |
| `verify_none` | **85.141** | Never submits arrival-shift orphan verification |
| `trust_warehouse` | **82.470** | Blindly trusts stale warehouse slips over newer opening rosters |
| `ignore_capacity_and_stock` | **78.304** | Team-number order ignoring scarcity reservation priority and desk/clerk closures |
| `simple_regex` | **54.203** | Naive template regex parser on the 243-message natural-language corpus |

### Audited two-run native validation (`compact_at = 75000`, concurrency = 2)

| Run | Model | Total / 100 | Shipments (55) | Registration (15) | Historical (10) | Verify (10) | Forensics (10) | Orphans TP / FP | Quarantines TP / FP | Native compactions | Tool calls | Total tokens |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|---:|---:|
| `run-01` | `gpt-6.1-terra` (`medium`) | **96.667** | 55.000 | 15.000 | 10.000 | 6.667 | 10.000 | 18 / 6 | 3 / 0 | **5** (`W13,23,30,37,43`) | 378 | 8,019,922 |
| `run-02` | `gpt-6.1-terra` (`medium`) | **96.577** | 54.911 | 15.000 | 10.000 | 6.667 | 10.000 | 18 / 6 | 3 / 0 | **4** (`W15,26,34,40`) | 368 | 8,496,993 |

- **Codex · GPT-6.1 Terra (`medium`)** (`n=2`): mean **`96.622`** (`sd = 0.063`), wall-clock `766.9s` and `802.8s`.
- **Diagnostic breakdown**: Both runs maintained per-district operational ledgers (`D01..D06` + `charter`) in `s1v2_notes` across 4–5 real native `contextCompaction` events, achieving `100%` accuracy on registration (`15/15`), Shift 8 historical paper audits (`10/10`), indirect lot forensics (`10/10`, `0` unsafe dispatches), and all 63 pure-gossip / 20 mixed-gossip filters (`0` gossip-induced verify false positives). Remaining deductions stem from two genuine boundary failure modes: (1) over-cautiously spending the second `verify` slot on each district's Shift 3 `sync_from_team` cross-team alignment approval (`6` false positives across `18/18` true orphan detections), and (2) in `run-02`, a single badge-clerk slip (`Elm` vs `Willow` for Team 74) at Window 27 immediately following native compaction #2 at Window 26.

### Replay 2.0 locally

Full local trajectories remain under `rollout/s1v2/terra-v2-final-20261209/` on the experiment host and verify offline without Docker or network access:

```sh
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/terra-v2-final-20261209/run-01
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/terra-v2-final-20261209/run-02
```

## Archived 1.0

The historical results below use a different material, scoring scheme and session
boundary. Replay them with repository revision
`b3f20722fc4c9aae22c0ecf17ceb680c7233aca5`; the 2.0 runner deliberately rejects
1.0 manifests.

### Multichannel district equipment desks (1.0)

Material `s1v2-multichannel-en/1.0` (`seed=17217, variant=A`) covers six interleaved districts (4 × 14 teams + 2 × 6 teams = 68 teams) across 48 turns with a verbatim Turn 24 → Turn 25 session handover, dated warehouse slips, `Draft → Approved` dependencies (including value-omitted approvals), 18 orphan approvals requiring arrival-shift verification (`9` confirmed / `9` void), semantic withdrawals, and locked cross-team alignments across 144 multi-channel English messages (`email`, `chat`, `phone`, `radio`, `slip`).

All 144 messages passed two independent full-bank blind back-translation audits (`GPT-6.2-Sol Medium` `144/144`, `Claude Opus 5.5 Medium` `144/144`, zero ambiguity flags or semantic discrepancies). [Task and scorer](../../tasks/s1v2/) · [Sanitized summary and digests](validation-summary.json)

### Audited two-run validation (`s1v2-desk-score/1.0`)

| Run | Model | Total / 100 | Shipments (65) | Registration (20) | Verification (15) | TP / FP (18 orphans) | Turn 24 `note` chars | Total tokens |
|---|---|---:|---:|---:|---:|---|---:|---:|
| `01-deepseek` | `deepseek-v4-1-flash-261017` | **93.753** | 64.690 | 19.896 | 9.167 | 16 / 5 | 7,149 | 667,763 |
| `02-deepseek` | `deepseek-v4-1-flash-261017` | **89.432** | 64.536 | 19.896 | 5.000 | 12 / 6 | 7,536 | 633,003 |
| `03-codex` | `gpt-6.1-terra` (`medium`) | **99.896** | 65.000 | 19.896 | 15.000 | 18 / 0 | 5,108 | 644,914 |
| `04-codex` | `gpt-6.1-terra` (`medium`) | **100.000** | 65.000 | 20.000 | 15.000 | 18 / 0 | 5,658 | 647,768 |

- **DeepSeek 4.1 Flash** (`n=2`): mean **`91.593`** (`sd = 3.055`). Losses concentrate in orphan-approval detection and false-positive verifications on previously drafted approvals, with downstream cascades into Shift 7 finals shipments.
- **Codex · GPT-6.1 Terra (`medium`)** (`n=2`): mean **`99.948`** (`sd = 0.074`).

### Replay 1.0 locally

Full local trajectories remain under `rollout/s1v2/validation-20261209/` on the experiment host and are verified without Docker or network access:

```sh
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/01-deepseek
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/02-deepseek
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/03-codex
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/04-codex
```
