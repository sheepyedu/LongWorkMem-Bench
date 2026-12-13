# S1v2 closed-loop league desk (3.4)

Material `s1v2-closedloop-en/3.4`; scoring `s1v2-closedloop-score/3.4`;
interface `s1v2-pull-tools/3.4`; handover `s1v2-native-continuous/3.4`.
Use Python 3.12 from the repository root. Rebuild `longworkmem-s1v2:en-v3` for this version.

3.4 rebuilds the event bank around measurable memory demands while retaining all
3.3/3.3.1 scoring fairness mechanisms. The four tools, 48 continuous windows,
312 messages and one-unit forms remain unchanged. Defaults are `compact_at=None`
and `note_budget="free"`; `code_mode_host` remains disabled.

**This is the default S1 release. Formal multi-model calibration is pending.**
The [author's rollout notes](../../rollout/s1v2/) describe two early 3.4 trials.
Report these separately from [historical 80-window runs](../../rollout/s1/).

After building the image below, `python -m tasks.codex_bench s1 RUN` starts a
native model run in a fresh directory and may incur provider charges.
For offline replay of an existing native run, use
`python -m tasks.codex_bench s1 RUN --replay`. The saved manifest identifies
the edition. A public oracle run checks the environment and scoring only.

## Interface and memory

Only `s1v2_inbox_list`, `s1v2_inbox_read`, `s1v2_notes` and
`s1v2_submit_window` are exposed. Documents and metadata exist only in their arrival
window; sealing archives them permanently. Reads accept 1–10 IDs. Openings state
exact teams, phases, mode, section and audit cutoffs.

Static lot syntax appears in rules, tool descriptions and validation errors:
`<kit>-L1` through `<kit>-L4`, without zero padding, for P1/P4/F1/F4.
Initial quantities and factory attributes remain exclusive to W1 `League/Opening`,
alongside standard capacities and the full schedule. Rosters arrive at local
Shift 1, dated slips at Shifts 1–2, and archive replies at the next local shift.

Notes support list/read/write/delete with atomic replacement and Python character
limits. Presets differ **only in total character capacity**:

| Preset | Keys | Characters/key | Total characters |
|---|---:|---:|---:|
| `free` (default) | 64 | 200,000 | 1,000,000 |
| `squeeze` | 64 | 200,000 | 10,800 |
| `tight` | 64 | 200,000 | 14,100 |
| `target` | 64 | 200,000 | 16,900 |
| `loose_120` | 64 | 200,000 | 49,100 |

The fresh-turn oracle uses seven readable JSON table keys, with literal legends
and no binary encoding, and scores 100 in every preset. Runtime, Circuit and
run_task accept named budgets or explicit limit maps. The host-only configure
handshake applies these before W1; manifest and replay bind the exact limits.

`compact_at=None` is the default: no `model_auto_compact_token_limit` override.
Zero or multiple native compactions are legal. Explicit positive `--compact-at N`
remains available. For native runs, `native_compaction_requirement_met` is true
under the default strategy, or when an explicit threshold produces at least one
observed event; an explicit threshold with zero events records false. Oracle
runs record null. Counts always come from native traces.

## Physical rules and scoring

The full public charter is [rules.py](rules.py). Six districts (four of 14 teams,
two of 6) interleave eight shifts. Each successful order consumes one unit.
Qualifier/invitational units return at the end of dispatch+10, available from the
next opening; final units never return. Quarantine is permanent. Physical
fulfillment applies quarantine, then attempts numeric team order. Empty,
quarantined and exposed-defective lots fail without negative stock or returns.
Receipts reveal no stock or fulfillment feedback; syntactically valid mistakes seal.

All-season kit authority precedes phase authority and baseline. Same-message
approvals share numeric M-ID precedence and tie by numeric team number, never
command index. Confirmed orphans retain their original arrival M-ID. The
oldest/newest amendment remains effective at local Shift 6. Premium stock first
satisfies local all-season demand, then the published six-window external-demand
reservation, including clean due returns. Mandatory substitutes remain P4→P1 and
F4→F1. Lots use lexicographic FIFO. Capacity notices arrive one local shift ahead;
clerk/desk assignment takes the first available clockwise paper destination.

The host reconstructs objective authorization over the participant's actual
successful history. Relative actual and emergency formulas use that history,
including prior noncompliant but physically successful shipments. A missing or
failed source creates no relative override. Fault identity/exposure remains fixed
physical instance truth: participant choices cannot rewrite defects.

Each shipping row requires **all** checks: successful fulfillment, correct kit
(including reservation/substitution), correct tag, FIFO, and both priority/capacity
routes. One exact subset dynamic program checks all five fields together over at
most 14 teams. The set of attempted rows determines both occupied slots and actual
lot consumption: successful rows debit their submitted lots, including successful
unpaid jumps; failed rows consume no stock. Kit/substitution, six-window free
surplus, FIFO and both routes use this same subset's remaining resources.
Only the highest-priority remaining team can earn credit when every check passes;
processing another team is an unpaid priority jump. Erroneous rows still occupy
their claimed slots. Healthy FIFO cursor drift relative to the canonical trajectory
is not an error when consistent with your own physical stock; skipping still-available
clean earlier lots on your own shelf, wrong local choices, real shortages and physical failures still lose credit.
For kit availability and six-window reserves, obligation stock includes actual
stock **plus blocked returns from successful shipments**. Quarantine does not remove
these units until the lot is objectively exposed. Failed shipments never invent
stock or returns. FIFO uses the first physically accessible, unquarantined and
unexposed lot of the independently required kit, so an accessible healthy successor
can earn credit without requiring the wrongly locked lot. If no accessible lot of
the required kit exists, the row cannot earn credit. Exposed lots and their returns
are excluded from all compliance calculations, whether isolated or not.
The scorer chooses the interpretation with most eligible compliant rows. Thus a
misplaced team can shift later valid overflow without clearing the window, while
arbitrary diversions, permutations, closed destinations and overcapacity lose
credit. Full credit requires original priority and all local checks. No claimed
participant intermediate state or submitted processing order is trusted.

Shift 8 rows are `[paper_kit,paper_tag,actual_badge_clerk,actual_handoff_desk,actual_lot_id]`.
Each row independently awards 2/5 for its exact objective historical paper pair
and 3/5 for the exact host-recorded triple of a successful actual shipment. Failed
or forfeited shipments earn zero actual credit. Incorrect paper cannot cancel
correct actual recall; truthful recall of an earlier shipping error is not
penalized again. Later approvals do not alter earlier cutoffs.

| Component | Maximum | Rule |
|---|---:|---|
| Shipping | 64 | Qualifier 14, invitational 22, final 28; equal district shares, then equal rows |
| Audit | 14 | Equal district shares; each row has independent 2/5 paper and 3/5 actual groups |
| Registration | 4 | 24 equal windows; exact four-value rows |
| Verification | 12 | `12 * max(0,(TP-FP)/24)` |
| Forensics | 6 | Two per timely clean case, minus two per unsupported isolation; display floored at zero, negative overflow deducted from total |

Isolation is timely from exposure through the next shipment inclusive. Any unsafe
dispatch cancels only its own case's points. Host-only forfeit seals a missing
submission for zero window points while processing due returns and retaining
notes, with no orders, isolation or archive requests. It is never a fifth tool.

An unsupported isolation is a lot whose first quarantine occurs before its exposure
(`turn < faults.get(lot, 49)`), including healthy lots and premature future-fault
guesses. With `M` unsupported lots, raw forensics is `2 * (clean_timely - M)`:
`forensics_points = max(0, raw_forensic)` remains nonnegative for display, while
`forensic_overflow = max(0, -raw_forensic)` is deducted from total score. The two-point
cost therefore continues after the displayed forensic component has reached zero.

Each unsupported lot also incurs a warehouse charge `B * U / W_total`:

- `B`: remaining shipping budgets, including the current window, out of 64.
- `U`: this lot's actual shelf units plus all pending return units before isolation.
- `W_total`: **all sixteen lots' initial inventory**, 120 units, identical for every kit.

There is no per-kit denominator or amplification factor. Charges add across lots,
are assessed once, and receive no refund from later fault exposure. Isolation of an
already exposed fault incurs neither unsupported-isolation charge; ordinary timing
and unsafe-dispatch rules still apply. Define
`isolation_penalty = forensic_overflow + sum(warehouse_charge)` and
`total = max(0, sum of the five displayed components - isolation_penalty)`.

The grade reports `warehouse_penalty`, `forensic_overflow`, and their sum
`isolation_penalty`. Each `unsupported_isolations` item records `lot`, `turn`,
`units`, `warehouse_fleet`, `remaining_shipment_points`, and `warehouse_penalty`.
The obligation ledger still prevents isolation from excusing premium delivery;
these charges preserve proportionality for small late mistakes.

## Material construction and acceptance

`events.py` defines the chronological paper history; `scenario.py` supplies physical
relative rules, capacities and evidence; `layout.py` independently interleaves each
district's messages under explicit anti-template constraints. The layout uses a
fixed presentation seed and preserves write/read dependencies. Alternate roster
seeds rename teams without changing the causal structure. District message counts
are 56, 54, 54, 52, 48 and 48; there are no empty calibration notices.

Historical audits mix pre-dispatch and post-dispatch integer cutoffs published in
`League/Opening` and each Shift 8 opening. Late approvals, withdrawals, relative
rules and archive confirmations never rewrite the earlier cutoff. True orphans
vary from zero to two per window, with no Shift 8 orphan; unresolved proposals,
wrong-triple near matches and long-delayed approvals remain distinct.

Paper synchronization locks the source's evolved paper value, excluding warehouse
slips. Relative kit rules instead copy a successfully fulfilled actual kit, and
count as kit authorities under their own scope and arrival M-ID. Serial-based tag
rules use the starting serial divided by 100. Four-hop routing, three-hop
kit/serial/tag/recheck causality and independent two-hop paths are tested by
perturbing their physical source records and checking the final destination.

All three cases have multi-column laboratory filters; the union covers serial,
rack, color and date. Each lab leaves three candidates; each canonical field set
has at least three, and the intersection is unique. Stress tests reconstruct
physical fulfillment for 36 trajectories, including all policy ablations, FIFO
skips, excess downgrades and missed verification. They measure uniqueness only
when the true faulty lot is present in the field candidates.

Chatter uses five natural business boundaries: hallway speculation, youth or
exhibition activity, 2025 reminiscences, break-room logistics and training-bench
maintenance. Rumors target real active team/field pairs with incorrect decoys.
Workshop attributes are independent and disjoint from the real factory table.
Lint bans explicit meta-disclaimers and all six real factory attribute pairs in
conversation, while narrowly redacting every declared filter occurrence in the
formal multi-column laboratory sentence. `manual_patches.json` remains `[]`.

The fresh-turn oracle retains readable table notes. Resolved proposals and void
archive records are removed, and completed route authorizations are discarded
once only paper-kit/tag audits remain; successful physical histories persist for
later cross-district references. The total peak is below the 10,800-character
`squeeze` limit with no opaque encoding or budget change.

`tests/test_v34.py` hard-asserts G0–G17, including fixed-history local interventions
and independently rerun full-policy score losses. `difficulty.py` exposes the
same measurements for inspection. The baseline suite includes ten new single-rule
ablations. If a deliberately wrong policy exhausts a family, it submits explicit
L4 attempts; the real physical ledger still decides success, without invented
stock or scorer credit. Oracle exhaustion remains an error.

## Calibration

Run `python -m tasks.s1v2.baselines all` for deterministic policy scores, and
`python -m tasks.s1v2.difficulty` for fixed-history cutoff and allocation effects.
These are calibration probes, not native model evaluation results.

## Build, replay and review

```sh
docker build -t longworkmem-s1v2:en-v3 -f tasks/s1v2/Dockerfile .
python -m tasks.s1v2.pipeline freeze
python -m tasks.s1v2.baselines all
python -m tasks.s1v2.difficulty
python -m tasks.s1v2.eval_runner --provider oracle --out-dir /tmp/s1v2-v34-oracle
python -m tasks.s1v2.eval_runner --replay /tmp/s1v2-v34-oracle/run-01
S1V2_TEST_DOCKER=1 python -m unittest discover -s tasks/s1v2/tests -v
S1_TEST_DOCKER=1 python -m unittest discover -s tasks/s1/tests -v
python -m unittest discover -s tests -v
git diff --exit-code -- tasks/s1 tests/test_public_protocol.py tests/english-materials.json
```

Pipeline entry points remain `export-workspaces`, `lint-shard`, `merge-and-lint`,
`export-blind-packets`, `diff-blind-audit`, `list-slips` and `export-peak-state`.
`export-workspaces --out-dir DIR` writes four translation shards (80/78/78/76),
the literal private metadata, and translation instructions.
Keep private semantics and physical truth outside participant/blind-review seats.

The Python 3.12 container runs as UID 65534, without network, with read-only storage
and dropped capabilities. Its final image excludes generator, player, scorer and
verifier. Host/container responses are checked byte-for-byte. Offline replay binds
native tool traffic, receipts, notes, materials and terminal status, without network
or subprocess. Native transport tests use a loopback dummy provider and incur no
model-evaluation charges. Legacy S1 and frozen materials remain unchanged.
3.3 native evaluation results (`GPT-6.1 Terra` medium, `compact_at=None`, `note_budget="free"`: `77.734921` and `49.516270`, mean `63.625596 ± 19.953599`), three-way post-rollout audit disclosures (off-trajectory forensic intersection ambiguity, W1 mass-quarantine incentive boundary, and zero-feedback phantom-L1 FIFO stickiness), and archived 3.2/2.0/1.0 baselines are documented in [rollout/s1v2/README.md](../../rollout/s1v2/README.md) and [rollout/s1v2/v33-validation-summary.json](../../rollout/s1v2/v33-validation-summary.json); replay each trajectory at its own frozen revision and never pool scores across versions.
