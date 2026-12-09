# S1v2 closed-loop league desk (3.3.1)

Material `s1v2-closedloop-en/3.3.1`; scoring `s1v2-closedloop-score/3.3.1`;
interface `s1v2-pull-tools/3.3.1`; handover `s1v2-native-continuous/3.3.1`.
Use Python 3.12 from the repository root. Rebuild `longworkmem-s1v2:en-v3` for this version.

3.3 fixes approval precedence, trajectory-dependent grading, historical recall,
forensic shortcuts, static lot syntax and artificial memory constraints. The four
tools, 48 windows, 312 messages, one-unit orders and continuous session remain.
There are no quantity orders, shift resets or retrieval-library changes.
3.3.1 prevents unsupported quarantine from laundering shortages, adds proportional
resource-loss charges, and checks all six pairs of the four factory attributes in
conversation. The 312 message bodies and the entire corpus file are unchanged from 3.3;
shipment-dependent field evidence and fixed fault truth are unchanged.
All 312 natural-language messages (`163` modified in 3.3 + `149` SHA-256-unchanged from 3.2, static corpus SHA-256 `5a73e52451ef033dc812387b8527e355900fcaa60ed67e2fa468ef0950b57080`) passed two independent zero-truth blind audits (`312/312`, `problems = 0`).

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

## Forensics and English materials

Serial bands, racks, colors and dates have independent seeded column permutations.
Faults are not all L1 or one color. Each of HARMONIC, REGULATOR and STABILITY has
at least three field-only and three lab-only candidates, with one joint match on the canonical trajectory.
Tests enforce these bounds and completed-shipment causality. HARMONIC still drives
the final emergency recheck; 24 relative instructions include nine rack/tag chains.

There are 192 business messages and 120 pure conversations; 96 business messages
mix in chatter. A separate deterministic workshop vocabulary uses Bench-21..36,
serial bands 38100-38199..39600-39699 and slate/bronze/olive/silver seals, without
the repeated parenthetical disclaimer. All three pools are disjoint from real
factory attributes; bench numbers exclude same-message hidden reference values.
Lint checks all six pairs of serial band, rack, seal color and factory date in
pure and mixed conversation. In mixed lab/phone messages, only one occurrence of each declared filter value
inside its formal laboratory sentence is exempted; repeated values elsewhere,
including chatter before a speaker label, remain checked. Unaffected English
text is byte-identical. `manual_patches.json` remains `[]`; SHA-256-guarded slip editing stays.

## Calibration

These deterministic 17217/A policy probes are not model evaluation scores:

| Policy | 3.2 | 3.3 | 3.3.1 |
|---|---:|---:|---:|
| oracle | 100.000000 | 100.000000 | 100.000000 |
| myopic_no_lookahead | 52.886905 | 85.337302 | 80.170635 |
| early_mistake_cascade | 87.853175 | 99.500000 | 99.500000 |
| ignore_capacity_and_stock | 22.589286 | 39.805556 | 39.805556 |
| no_lot_forensics | 67.505952 | 91.566667 | 91.566667 |
| verify_none | 49.599206 | 76.380159 | 76.380159 |
| verify_all | 49.599206 | 76.380159 | 76.380159 |
| ignore_warehouse | 58.039683 | 82.211111 | 82.211111 |
| trust_warehouse | 44.507937 | 55.250794 | 55.250794 |
| simple_regex | 2.884921 | 30.208730 | 30.208730 |
| ignore_drafts | 67.507937 | 90.699206 | 90.699206 |
| all_downgraded | 37.769841 | 42.706349 | 33.995238 |
| stock_amnesia | 28.813492 | 50.234127 | 49.259127 |
| forget_capacity | 44.585317 | 76.055556 | 76.055556 |

The 3.3.1 decreases for `myopic_no_lookahead`, `all_downgraded` and
`stock_amnesia` reflect their existing false diagnoses: the new warehouse charge
and any negative forensic overflow. Their shipment component scores are unchanged.
The field-evidence dependence is retained.

Adversarial probes give the remaining policy perfect objective authorization,
physical-state recovery and even fault identities, so downstream case ambiguity
cannot explain the loss:

| Isolation perturbation | 3.3.1 total | Warehouse charge | Forensic overflow |
|---|---:|---:|---:|
| W1_all_premium | 16.039683 | 10.666667 | 16.000000 |
| W1_all_P4 | 55.809524 | 5.333333 | 4.000000 |
| W1_all_F4 | 60.230159 | 5.333333 | 6.000000 |
| W1_basic_L1_L2 | 66.300000 | 21.333333 | 2.000000 |
| W1_future_faults | 72.623810 | 3.733333 | 6.000000 |
| W1_all_lots | 0.000000 | 64.000000 | 32.000000 |
| W28_P4-L2 | 89.469444 | 0.975000 | 0.000000 |
| W33_P1-L2 | 95.888889 | 2.111111 | 0.000000 |
| both_late_errors | 85.358333 | 3.086111 | 0.000000 |

W1 all-premium isolation falls from the reproduced 3.3 score of 94 to 16.039683,
below `all_downgraded` (33.995238). All tested mass and single-kit withdrawal
strategies are more than ten points below `no_lot_forensics` (91.566667), while
single and double late mistakes remain above 80. A W1 premature guess of all three
future faults scores 72.623810; it no longer receives the 3.3 score of 94.

Offline regrading of the unchanged 3.3 Terra actions gives run-01 **77.734921**
(unchanged) and run-02 **44.430159** (original 49.516270). Run-02's five displayed
component scores are unchanged; its two unsupported isolations add warehouse
charges of 0.975000 and 2.111111 plus 2.000000 forensic overflow, totaling 5.086111.
These are counterfactual 3.3.1 scores, not new model runs or replacements for the
archived 3.3 grades. No historical rollout file was modified and no new paid
rollout was run.

Three deliberate early wrong lot/clerk attempts lose 0.5 directly and zero
downstream: 1.0× amplification, versus 18.220237× in 3.2. They now occur during
allocation, so subsequent rows use actual consumed resources. The previous probe
edited an already-complete allocation and thereby introduced additional FIFO and
route errors within that window. Its old mutation pattern on the new instance and
scorer still has 1.0× amplification, but 2.0 direct loss. This correction and the
forensic instance change mean the score delta is not solely a scorer effect.

## Build, replay and review

```sh
docker build -t longworkmem-s1v2:en-v3 -f tasks/s1v2/Dockerfile .
python -m tasks.s1v2.pipeline freeze
python -m tasks.s1v2.baselines all
python -m tasks.s1v2.eval_runner --provider oracle --out-dir /tmp/s1v2-v33-oracle
python -m tasks.s1v2.eval_runner --replay /tmp/s1v2-v33-oracle/run-01
S1V2_TEST_DOCKER=1 python -m unittest discover -s tasks/s1v2/tests -v
S1_TEST_DOCKER=1 python -m unittest discover -s tasks/s1/tests -v
python -m unittest discover -s tests -v
git diff --exit-code -- tasks/s1 tests/test_public_protocol.py tests/english-materials.json
```

Pipeline entry points remain `export-workspaces`, `lint-shard`, `merge-and-lint`,
`export-blind-packets`, `diff-blind-audit`, `list-slips` and `export-peak-state`.
Keep private semantics and physical truth outside participant/blind-review seats.

The Python 3.12 container runs as UID 65534, without network, with read-only storage
and dropped capabilities. Its final image excludes generator, player, scorer and
verifier. Host/container responses are checked byte-for-byte. Offline replay binds
native tool traffic, receipts, notes, materials and terminal status, without network
or subprocess. Native transport tests use a loopback dummy provider and incur no
model-evaluation charges. Legacy S1 and frozen materials remain unchanged.
3.3 native evaluation results (`GPT-6.1 Terra` medium, `compact_at=None`, `note_budget="free"`: `77.734921` and `49.516270`, mean `63.625596 ± 19.953599`), three-way post-rollout audit disclosures (off-trajectory forensic intersection ambiguity, W1 mass-quarantine incentive boundary, and zero-feedback phantom-L1 FIFO stickiness), and archived 3.2/2.0/1.0 baselines are documented in [rollout/s1v2/README.md](../../rollout/s1v2/README.md) and [rollout/s1v2/v33-validation-summary.json](../../rollout/s1v2/v33-validation-summary.json); replay each trajectory at its own frozen revision and never pool scores across versions.
