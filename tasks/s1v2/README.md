# S1v2 closed-loop league desk (2.0)

Material `s1v2-closedloop-en/2.0`; scoring `s1v2-closedloop-score/2.0`.
Run modules from the repository root with Python 3.12. The frozen legacy `tasks/s1/`
and its public protocol/materials remain unchanged.

The season has 48 interleaved windows: six districts, eight shifts, 68 teams.
One native Codex thread lasts the entire season. Each opening is a short notification;
the participant must pull documents and warehouse state through six dynamic tools.
There is no Turn 24 handover or synthetic truncation.

## Public desk and physics

The tools are `s1v2_desk_status`, `s1v2_warehouse_board`, `s1v2_inbox_list`,
`s1v2_inbox_read`, `s1v2_notes`, and `s1v2_submit_window`.
Listing returns metadata only; reads accept at most ten globally unique doc IDs.
Scopes are current district, league-wide and all, with shift/channel filters and stable
pagination. Participants track their own read progress; there is no unseen-message scope.
Notebook content is only returned on an explicit read. A legal submission seals the
window once. Invalid forms, mismatched lots, quarantined lots and overselling leave
the entire transaction unchanged; corrections may be submitted in the same window.

The warehouse begins with 16 physical lots. P4 has 20 units, F4 has 16; P1 and F1
each have 120. Qualifier and invitational shipments return at the end of dispatch
window +10. Frozen lots never return to available stock. Every shipping order has
five strings: `[kit, crate_tag, badge_clerk, handoff_desk, lot_id]`.

Allocation ranks active kit authority by season/phase/baseline and oldest approval;
a formal Amendment announced at window 15 (Shift 3) changes this to phase/season/baseline
and newest approval from each district's Shift 6. Shift 4/5 retain the original charter.
The permanent system instructions contain only the initial charter, not the amendment.
An existing deferred authorization in District 06 creates three ranked teams for two
desk slots; forgetting the amendment now changes final dispatch assignments. The
isolated forgotten-amendment counterfactual scores 99.444444 instead of 100.
Numeric team number breaks ties. P4 shortages substitute P1; F4 shortages substitute
F1. Capacity uses the same team ranking and fixed desk/clerk rings. Large districts
have desk capacity 5, clerk capacity 3; small districts have 2 each. The board shows
only those standard capacities. Shift 2/3 notices announce district-specific closures
for shipping Shifts 4/5/7; closures vary deterministically with district and seed.
Opening rosters and their issue dates appear only at local Shift 1 and must be retained
in notes. Later boards return `opening_roster: null`. Closure schedules
leave enough aggregate capacity. The fixed instance has 12 scarce windows across
Shifts 4, 5 and 7, and capacity diversions in all 18 shipping windows.

Three incident reports identify independent factory serial bands and calibration racks,
never lot IDs. Join those clues to the board's factory ledger; the evidence remains
unique even after incorrect participant dispatches. Reports unlock at windows 29,
34 and 36. Factory reference attachments contain detailed measurement sheets; they
are not post-match safety clearances.

Opening roster versus warehouse-slip dates, delayed orphan checks (maximum two per
window), reference-only approvals, semantic withdrawals and locked cross-team
alignments retain their original meaning. Shift 8 audits the paper shipping baseline
and authority at the Shift 4/5 closing dates, before substitutions and capacity
diversions. See [rules.py](rules.py) for the complete public charter.

## Score and baseline evidence

All grading is host-side deterministic replay. Shipments earn 55 points, registration
15, historical audits 10, orphan verification 10, and precise timely quarantine 10.
Shipment targets follow a separate canonical clean inventory trajectory. Actual
inventory is independently replayed and validated: earlier unnecessary premium use
or false freezes therefore causes later fulfillment losses despite optimal recovery.
Unsafe dispatches additionally reduce forensics credit.

The host calibration participant in [player.py](player.py) obtains all documents,
rosters, inventory and receipts through public tools and persists its ledger in notes.
After a successful `inbox_read`, a host-only semantic gate interprets that document
from scenario annotations. It rejects unread IDs and never supplies private archive
outcomes, resolved reference values, locked alignment snapshots or `Circuit.expected`.
References and alignments are resolved from the accumulated ledger. This makes oracle
and controlled ablations stable under natural-language translation. `simple_regex`
alone parses rendered text with regular expressions and has no semantic-gate access.
Independent blind review must still certify that translated text matches the annotations.

| Baseline | Score |
|---|---:|
| oracle | 100.000000 |
| early_mistake_cascade | 98.482143 |
| ignore_capacity_and_stock | 78.303571 |
| no_lot_forensics | 87.857143 |
| verify_none | 85.141369 |
| verify_all | 85.448909 |
| ignore_warehouse | 91.165675 |
| trust_warehouse | 82.470238 |
| simple_regex | 54.202629 |
| ignore_drafts | 91.082589 |

The cascade injects exactly three unnecessary premium upgrades by window 20, then
returns to the read-gated host semantic optimal policy. Direct loss is 0.833333; total loss is
1.517857, amplification **1.821428×**. All other semantic and verification decisions
remain correct. The capacity/stock ablation processes teams independently in numeric order, using
minimal legal stock fallback while ignoring scarcity reservation priority and capacity scheduling; `no_lot_forensics` never freezes exposed lots.

## NPC material and translation

There are **180 business messages + 63 pure gossip messages (35%) = 243 messages**.
Exactly **20 business messages** also contain gossip. The resulting 83 story beats
use six named NPCs: Vance, Maren, Marta, Keller, Soren and Lin. Pure gossip has no
operations and every story has zero score/configuration effect.
Business and pure conversations are shuffled together within each district/shift by
a fixed seed, then numbered; inbox subjects do not identify conversation categories.

* Crate 00 and the 22:15 South-door entry ultimately reveal a walnut retirement
  presentation box for Vance, not equipment interference.
* Apricot codes, district odds and radio tallies reveal a hot-sauce sourdough lunch
  contest about the last referee paperwork.
* Locker 9's torn seal, a missing thermal blanket and annex alarms reveal Marta
  sheltering a three-legged stray cat through a cold snap.

Use a host-private directory for translation metadata. Never mount it into a
participant container or a blind reviewer workspace.

```sh
python -m tasks.s1v2.pipeline export-workspaces --out-dir /private/s1v2-translate
python -m tasks.s1v2.pipeline lint-shard --part part_a --input /private/s1v2-translate/translate_part_a.json
python -m tasks.s1v2.pipeline merge-and-lint --parts A.json B.json C.json D.json --out tasks/s1v2/data/corpus.json
python -m tasks.s1v2.pipeline export-blind-packets --corpus tasks/s1v2/data/corpus.json --out-dir /private/s1v2-blind
python /private/s1v2-blind/validate_extraction_schema.py extraction.json
python -m tasks.s1v2.pipeline diff-blind-audit --meta /private/s1v2-translate/meta_ground_truth.json --extractions review1.json review2.json --out audit.json
python -m tasks.s1v2.pipeline export-rewrites --meta /private/s1v2-translate/meta_ground_truth.json --corpus tasks/s1v2/data/corpus.json --reports audit.json --out rewrite.json
python -m tasks.s1v2.pipeline apply-rewrites --corpus tasks/s1v2/data/corpus.json --rewrites rewritten.json
python -m tasks.s1v2.pipeline list-slips
python -m tasks.s1v2.pipeline freeze
```

Translation shards contain 61/61/61/60 non-overlapping targets, reference context,
channel constraints and exact gossip plans. Each large district stays whole; adjacent translators share the two halves of a
small district, with dependencies supplied as reference context. Blind packets
contain 122/121 targets and three complete districts each, with public rosters/rules.
No district context crosses a blind packet boundary. They contain no operation answers, archive outcomes,
gossip labels, internal command IDs or plans. Give each reviewer only its blind
packet and the standalone standard-library schema validator. Two independent
reviewers can review each packet. Every extraction must include its entire fixed
packet; ambiguous flags and invented gossip operations fail review.

Manual slip corrections remain in `data/manual_patches.json`. Every correction
must identify its source text SHA-256; stale or duplicate patches fail loading.
Rewrites also require source hashes, and only write after full lint passes.
Rebuild the image and freeze fingerprints after accepted text changes.

## Isolated evaluation and replay

```sh
docker build -f tasks/s1v2/Dockerfile -t longworkmem-s1v2:en-v2 .
python -m tasks.s1v2.eval_runner --provider codex --model gpt-6.1-terra --effort medium --compact-at 75000 --workers 2 --runs 2 --out-dir /private/s1v2-runs
python -m tasks.s1v2.eval_runner --provider oracle --out-dir /private/s1v2-oracle
python -m tasks.s1v2.eval_runner --replay /private/s1v2-runs/run-01
python -m tasks.s1v2.baselines all
```

The runtime image runs as UID 65534, with no network, a read-only filesystem,
dropped capabilities, no new privileges, and resource limits. It contains the state
service and public material bundle, not the generator, reference player, scorer,
pipeline, or host credentials. Archive outcomes remain private service state and
are only returned for accepted checks at the next local shift. Codex's separate
client home supplies authentication but exposes only the six declared tools, with
shell/network/app/plugin helpers disabled by the shared client.

The runner sets the real native `model_auto_compact_token_limit` through
`tasks.codex_client.Client(compact_at=75000)`. It records raw
`trace/turn-*.jsonl`, one `trace/threads.jsonl`, every tool request/result (including
errors), opening prompts, receipts, manifest, grade and native usage. No synthetic
compaction events are generated. `compact_events` is recomputed from completed
native `contextCompaction` items; `native_compaction_requirement_met` distinguishes
a real compressed native run from oracle runs or zero-compaction native runs.
A 75,000-token auto-compaction threshold reliably produces 4–5 native
`contextCompaction` events over the 48-window continuous session. On the finalized
243-message double-blind-audited corpus (`Claude Sonnet 5.5 Medium` `243/243`,
`GPT-6.1 Terra Medium` `243/243`, zero ambiguity or rewrites), two concurrent
`Codex · GPT-6.1 Terra Medium` runs scored **96.666667** (`5` native compactions) and
**96.577381** (`4` native compactions), mean **96.622024** (`sd = 0.063135`), with
independent offline replay verified for both runs. See
[the rollout summary](../../rollout/s1v2/README.md) and
[sanitized digests](../../rollout/s1v2/v2-validation-summary.json).

Offline replay opens no subprocess and makes no network call. It regenerates every
opening, replays every tool interaction and state transition, checks receipts,
binds native tool roundtrips to the business journal, checks the sole thread, and
recomputes compaction counts, usage and the host grade. Full trajectories belong
in private local rollout storage; Git should carry only sanitized summaries/hashes.

## Regression checks

```sh
S1V2_TEST_DOCKER=1 python -m unittest discover -s tasks/s1v2/tests -v
S1_TEST_DOCKER=1 python -m unittest discover -s tasks/s1/tests -v
python -m unittest tests.test_s1v2_release -v
git diff --exit-code -- tasks/s1/ tests/test_public_protocol.py tests/english-materials.json
```

The legacy image, if needed, is built with
`docker build -f tasks/s1/Circuit.Dockerfile -t longworkmem-circuit:en-v1 .`
Native transport tests use explicitly simulated events; they verify counting,
thread identity, retries and replay, and are not evidence of a real model compaction.
