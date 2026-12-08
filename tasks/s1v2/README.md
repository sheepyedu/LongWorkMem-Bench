# S1v2 closed-loop league desk (3.1)

Material `s1v2-closedloop-en/3.1`; scoring `s1v2-closedloop-score/3.1`;
interface `s1v2-pull-tools/3.1`; handover `s1v2-native-continuous/3.1`.
The default image is `longworkmem-s1v2:en-v3`. Run the commands below from the
repository root with `/Users/sssn/.local/bin/python3.12`.

The frozen 312-message 3.1 natural-language corpus retains 295 reviewed 3.0 message
bodies verbatim, polishes the eight decoupled capacity/incident bodies and nine updated
factory-seal references, moves fourteen advance capacity notices one local shift earlier,
and passes fresh full-season double-blind audit (`312/312`, zero problems) across both
`Claude Sonnet 5.5` and `GPT-6.1 Terra` in zero-truth isolated workspaces. Legacy S1
and its frozen public materials remain unchanged.

## Closed public interface

Only `s1v2_inbox_list`, `s1v2_inbox_read`, `s1v2_notes` and
`s1v2_submit_window` are exposed. Metadata pagination and channel filtering cover
only the current open window. Reads accept 1–10 document IDs; sealing permanently
archives the window. Each opening states the exact team/phase requests, task mode,
and any historical paper cutoff.

The first window contains the complete sixteen-lot opening ledger, factory
attributes, district capacities and 48-window master schedule. District opening
rosters arrive at local Shift 1; dated baseline warehouse slips arrive during
Shifts 1–2. These are deterministic reference documents outside the 312 translated
messages. Requested orphan checks appear as dynamically generated Archive
Verification Reply documents at the next local shift. Non-orphans receive only
`NO EXCEPTION RECORD FILED`.

Submission validates syntax, requested teams/phases, domain values, known lot
names and kit prefixes. All syntactically legal submissions seal, including
overselling, zero-stock, quarantined and defective-lot orders. Receipts contain
only turn, desk, shift, submitted, verify_accepted, verify_rejected,
quarantine_lots and status. The runtime has no physical stock ledger or defect
truth. Host and container tool responses and receipts must match byte for byte.

Host-only `forfeit(turn, reason)` seals an unsubmitted window for zero business
points after normal completion (`no_submit`), deadline interruption (`deadline`),
or a native provider failure (`provider_block`). Notes persist, due returns settle,
and no shipment, isolation or archive reply is generated. The receipt has empty
`submitted`, `status="forfeited"` and `forfeit_reason`. It is never a fifth tool.
A successfully sealed window is never forfeited again after a later error.
More than four provider failures terminate the run as failed. A complete run may
contain forfeited windows; this is not a claim that the model submitted all 48.

## Physical and causal rules

Six districts (four with 14 teams, two with 6) interleave eight local shifts.
Adjacent windows always switch district; all six opening rosters precede the first
shipment at window 12. Qualifiers occur at windows 12, 14, 17, 21, 24 and 25.
Shifts 5–8 interleave fast and slow districts instead of synchronized shift blocks. Qualifiers,
invitationals, returns, new authorizations and capacity closures overlap.
All 18 capacity notices arrive one local shift before use: Shifts 3, 4 and 6
announce capacities for Shifts 4, 5 and 7. REGULATOR and STABILITY evidence remains
at Shift 5; message IDs are stable despite the capacity moves.

A clean successful dispatch consumes one unit. Qualifier/invitational shipments
return at the end of dispatch window +10; final shipments never return.
Quarantine is permanent, including returned units. Host fulfillment first applies
quarantine, then processes numeric team order. Failed orders neither consume
negative inventory nor create returns. A shipping row requires successful fulfillment
and all five canonical values to match exactly; any wrong field loses that entire row.
P1 and F1 opening lot quantities are (12, 8, 8, 40); P4 and F4 remain (3, 3, 2, 2).
Basic lots exhaust and rotate, and due returns re-enter lexicographic selection.

All-season kit authority always has highest allocation priority. An advance
amendment changes same-class tie order from oldest to newest at local Shift 6.
Premium stock remaining after local all-season demand is constrained by the
minimum cumulative surplus across the next six windows, counting only
already-effective external all-season demand and already-in-transit clean
returns. End-of-window returns first become available at the next opening.
The default instance has eight shipping windows with actual reservation-induced
downgrades. See [rules.py](rules.py) for the complete public formula and rings.

There are 24 relative actual-shipment instructions: 15 direct actual clerk/desk/tag
references and 9 actual-lot → factory-rack → tag formulas. Three field/laboratory
cases each retain three laboratory-only candidates across multiple kits. Only the
actual-recipient set intersection/union then laboratory intersection isolates the
single fault lot. One final emergency order completes the
flagship chain. Literal semantic operations contain source district/team/phase,
actual-dispatched basis, ring/arithmetic offsets and independent filters; they
contain no resolved target value or inferred defective lot.
Twelve rules already change invitational shipments; Shift 6 spot checks request
both invitational and final paper records for 2–3 recently active teams. Six final
rules cite another district's completed shipment. Targets, candidate values,
fields and offsets vary by district and seed. Half the Shift 8 audits use qualifier
at Shift 4 plus invitational at Shift 5; the other half use invitational at Shift 5
plus final at Shift 6, before the later final overrides.

Each district has two value-bearing paired approvals, five reference-only approvals,
four genuine orphans and two filed drafts that never receive approval. Whole-season
totals are 12, 30, 24 and 12 respectively. Concrete approval wording therefore
cannot identify an orphan without the earlier draft ledger.

The flagship starts with District 01's first-team orphan approval (window 1),
confirmed at window 7. Its qualifier allocation at window 12 has actual clerk Fir
and lot P4-L1; its warehouse baseline alone supplies P1, so the premium shipment
depends on the confirmation. That lot returns at window 22 and is dispatched to
District 02's first team at its window-23 invitational. Joint field evidence at
window 29 and laboratory evidence at window 30 uniquely identify it. At window 37, all affected
District 02 invitational recipients receive final clerk and crate overrides from
the original actual clerk and the defective lot's rack. The dedicated test
perturbs each preceding link and verifies downstream final losses.

## Bounded readable memory

Notes support only list/read/write/delete. The list result includes per-key
lengths, total characters and all three limits. Writes are atomic on every limit;
Unicode characters count as characters, not UTF-8 bytes.

| Preset | Keys | Characters/key | Total characters |
|---|---:|---:|---:|
| ultra_tight | 8 | 3,500 | 12,500 |
| tight (default) | 8 | 4,000 | 14,100 |
| target | 8 | 5,000 | 16,900 |
| relaxed | 8 | 12,000 | 59,300 |

The fresh-turn oracle creates a new player at every window and transfers state
only through seven readable JSON-text notebook keys containing compact table rows.
The league key gives column headers and a literal abbreviation legend: for example,
`O 14 A K P4 05 C` under shift `1` means orphan approval, Team 14, all season,
kit P4, message M05, confirmed. `14 P4 43 Fi E 1` is the actual five-tuple
P4 / 43 / Fir / East / P4-L1 for Team 14. There is no binary, base64 or opaque codec.
Expired slips are discarded on arrival. All-team future windows use `*` with the
local roster; returns with equal due-window/lot are counted on one row. Completed
schedule rows and the just-completed shift's capacity notice are removed; future
capacity notices persist. Solved cases retain only their
identified lot, and a district's paper ledger is retired after its final audit.
Original command order, unresolved drafts, archive status and completed qualifier/
invitational actual tuples remain available wherever later work needs them.
The instance peaks at window 34 with 10,139 total characters; no key exceeds
2,785 characters. All four presets score exactly 100.000000 with a new player each window.

`Runtime`, `Circuit` and `eval_runner.run_task` accept `note_budget`.
The engine's host-only initialization `configure` handshake selects a preset
or explicit limit map before the first prompt. This requires no image rebuild.
The runner records the selected budget and its resolved limits in the manifest;
offline replay validates them and every budget-dependent tool response.

```sh
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.pipeline export-peak-state --out /tmp/s1v2_v3_peak_state.json
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.eval_runner --provider oracle --note-budget tight --out-dir /private/s1v2-v3-tight
```

The peak-state export contains all six districts' effective business state,
original-order authorizations, unresolved proposals/confirmations, valid dated baselines,
completed actual allocations, current stock, pending returns, forensic cases and
future schedule, with readable notebook snapshots and per-key sizes for compression
calibration. The exporter searches all 48 windows; it excludes obsolete slips and
elapsed schedule entries and contains no unread message operations or future answers.

## Baselines and scoring

Shipping earns 60 points (qualifier 15, invitational 20, final 25), registration 7,
historical paper audits 15, selective archive verification 8 and timely precise
quarantine 10. Shipping phase budgets split equally across six districts; registration
is 7/24 per window and each audit is 15/6. Each paper row needs all four values to
match exactly. Verification is `8 * max(0, (TP-FP)/orphans)` and forensics is
`10 * max(0, (timely_quarantines-false_quarantines-unsafe_dispatches)/faults)`.
The canonical clean
trajectory and the participant's actual fulfillment ledger are separate.
The calibration oracle uses a read-gated literal interpreter: unread documents,
private archive outcomes, resolved relative targets and inferred fault IDs are
never returned by the gate. Derivations, inventory, returns and reservations are
computed by the player. `simple_regex` is a text-only ablation with no gate.

Deterministic 3.1 calibration results for 17217/A (not model evaluation scores):

| Policy | Score |
|---|---:|
| oracle | 100.000000 |
| myopic_no_lookahead | 55.338294 |
| early_mistake_cascade | 81.807540 |
| ignore_capacity_and_stock | 33.555060 |
| no_lot_forensics | 69.861111 |
| verify_none | 45.518849 |
| verify_all | 45.518849 |
| ignore_warehouse | 67.768849 |
| trust_warehouse | 46.774306 |
| simple_regex | 11.754960 |
| ignore_drafts | 72.497024 |
| all_downgraded | 45.973710 |
| stock_amnesia | 34.476190 |
| forget_capacity | 57.141369 |

The cascade policy makes exactly three early wrong-lot/clerk choices, then follows
the public rule solver. Direct loss is 0.714286; downstream loss is 17.478174.
A wrong physical record can break later forensic identification and emergency
rechecks. Those are real consequences of the participant's trajectory.

## Translation and six-district blind review

The season contains 192 business messages and 120 pure conversations (38.46% of
all messages). Exactly 96 business messages also mix in conversation (50%).
Six named office characters discuss actual teams, equipment, counters, clerks and
factory attributes. The four disguises are aborted/unfiled proposal rumors,
last-season practice anecdotes, unchanged-duty complaints and normal cosmetic
checks. Generator validation enforces zero team/field overlap between aborted
rumor bait and every real command or relative-rule target in that district. Aborted
rumors cycle through the complete unused team/field pool with varied scopes and
decoy values; other conversations rotate actual teams, clerks, counters and all
sixteen factory records. Mixed conversations exclude hidden reference-only values.

`export-workspaces` creates four balanced 78-message shards, part_a through
part_d, with literal operations and gossip boundaries. `export-blind-packets`
creates six independent 52-message packets, blind_d01.json through blind_d06.json.
Each packet contains its complete district messages and public reference material,
with no operation answers, internal command IDs, archive outcomes or gossip labels.
Actual-dispatch instructions are extracted as literal rules; reviewers need not
simulate other districts. Export refuses truth files or symlinks in its destination.

`diff-blind-audit` accepts six extraction files and requires full-season coverage,
no duplicates across files, no ambiguity flags and exact operation lists. One
single-district file is explicitly marked as a debugging scope; a partial
multi-district set cannot pass. Run each independent reviewer's six outputs
separately. The standalone schema validator requires only the standard library.

```sh
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.pipeline export-workspaces --out-dir /private/s1v2-v3-translate
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.pipeline lint-shard --part part_a --input /private/s1v2-v3-translate/translate_part_a.json
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.pipeline merge-and-lint --parts A.json B.json C.json D.json --out tasks/s1v2/data/corpus.json
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.pipeline export-blind-packets --corpus tasks/s1v2/data/corpus.json --out-dir /private/s1v2-v3-blind
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.pipeline diff-blind-audit --meta /private/s1v2-v3-translate/meta_ground_truth.json --extractions d01.json d02.json d03.json d04.json d05.json d06.json --out audit.json
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.pipeline list-slips
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.pipeline freeze
```

Keep private translation metadata outside participant and blind-review workspaces.
The manual patch file remains `[]`; hash-guarded rewrite and patch support remains
available. Rebuild the image and freeze fingerprints after accepted translation.

## Execution and regression

```sh
docker build -f tasks/s1v2/Dockerfile -t longworkmem-s1v2:en-v3 .
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.eval_runner --provider codex --model gpt-6.1-terra --effort medium --compact-at 28000 --note-budget tight --workers 2 --runs 2 --out-dir /private/s1v2-v31-runs
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.eval_runner --replay /private/s1v2-v31-runs/run-01
/Users/sssn/.local/bin/python3.12 -m tasks.s1v2.baselines all
S1V2_TEST_DOCKER=1 /Users/sssn/.local/bin/python3.12 -m unittest discover -s tasks/s1v2/tests -v
/Users/sssn/.local/bin/python3.12 -m unittest tasks.s1v2.tests.test_v31.NativeWireTests -v
/Users/sssn/.local/bin/python3.12 -m unittest tests.test_s1v2_release -v
git diff --exit-code -- tasks/s1/ tests/test_public_protocol.py tests/english-materials.json
```

The container uses Python 3.12, UID 65534, no network, a read-only filesystem,
dropped capabilities and resource limits. Its final image contains no generator,
reference player, physical scorer, defect truth, pipeline or credentials.
There is one continuous native thread; actual native compaction events, usage,
tool journals, receipts and budget termination are recorded separately. Offline
replay uses no subprocess/network and binds raw native requests and replies to
the business journal before recomputing the grade. Host forfeits bind the native
terminal status, trace digest and receipt digest; forged reasons are rejected.
S1v2 opts into supported CLI feature disabling, including `code_mode_host` and
`unified_exec`, and direct-call enforcement. Its isolated client model catalog
overrides cached `code_mode_only` routing with `direct`, disables the node REPL,
search and model-selected native helpers, and uses standard Responses tool lists.
The original model card's other settings are retained; a missing cached card uses
a standalone fallback with no task-specific instructions. User-input tools are
disabled for this unattended seat. `exec-` calls and unknown tools never reach the
runtime and invalidate replay. Shared client/trace extensions default off.
`NativeWireTests` starts the installed `codex app-server` against a loopback SSE
provider with a dummy key (no login or external provider needed). It checks exactly
four public function tools, a direct inbox call and returned result, and absence of
the disabled code-mode host error, including missing-cache/model fallbacks. It is
skipped only when the `codex` executable is unavailable.
The native compaction threshold defaults to 28,000; actual compaction counts remain
measured, not assumed. Former 2.0/3.0 results remain historical evidence and must be
replayed with their own frozen version rather than interpreted as 3.1 validation.
