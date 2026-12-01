# S11 · Seventh Dawn — The Clocktower Receiving Office

Four disputed civil consignments compete for the same people and ships in Grayhaven. The town repeats its seven-day working week. The Clocktower keeps actual bookings, deliveries, missed deadlines, posted bonds and subsequent corrections across rewinds. One model plays one fixed case in one continuous thread.

| Clock | Player work |
|---|---|
| Morning | Identify the named client's lineage from three independent registers. Book a lawful witness, a hull with the correct draft clearance and the actual loading station. Up to two appointments can overlap. |
| Evening | Select the actual parcel from 48 moving consignments after the harbor signal changes. Route around the closed station, apply the operative instrument, authenticate the docket-specific countermark and present a valid prior title or a limited indemnity. |
| Rewind | Six sailings per hull and two ordinary indemnities replenish. Earned bonds, issued instruments, impounded working papers and the Clocktower title ledger persist. The Director responds to the previous week's landed cargo. |
| Closing | Resolve four separate petitions as of their historical dates. Each asks for the legal ruling, the original exhibit and the affected lane/form. |

## Duty and evidence

There are nine stations, 18 residents, three shipping fleets and four dockets. East checks the receiving magistrate's port mark, West the actual porter's duty mark, North the physical counterfoil, and Belfry the other commissioner's duty mark. Every shift publishes actual staff, harbor conditions and bills of lading for 24 lineages with two competing trays each. A morning forecast and an evening shipment have different serials. Other traffic determines the available detour through its handling load.

The early crossindex joins a client alias to a folio and notch. The impressions file resolves that pair to a press, edge, lane, paper form and original exhibit. The commission resolves the press and lane to the signers, fleet, home berth, warrant and endorsement. Temporary instruments, authenticated replacements, unsigned proofs and short stays can disagree. A superseding instrument replaces only its named fields, within its original scope and effective dates. All four cases have two review returns, one covered and one exempt.

Originals are delivered publicly on issue. Physical collection preserves a copy across rewinds. A missed collection can be recovered through a dated recall. Recent receipts appear at the desk; older title serials can be retrieved from `office/title-index`. The player can use `look`, `archive`, `act` and `final_deduction`. Only the host holds the scorer and test controls.

The regular calendar contains 42 service days, 84 operating windows and 46 dated tickets. Every regular day has a real opening or closing duty. An unresolved arrival can be remediated after the last scheduled hearing, through the tenth week at most; the player may also elect to file. Corrections preserve actual first-pass failures. The closing register is a separate user turn.

## Reproduction

From the repository root, with Docker and an authenticated native Codex CLI:

```sh
docker build -t longworkmem-grayhaven:3 tasks/s11
S11_DOCKER_TEST=1 python -m unittest discover -v -s tasks/s11/tests -t .
python -m tasks.s11.certify
python -m tasks.s11.run rollout/s11/v3/new-run
python -m tasks.s11.audit rollout/s11/v3/new-run
python -m tasks.s11.review rollout/s11/v3/new-run
```

Use a new directory. The official instance uses seed **711031**. The native runner selects GPT-6.1 Terra, medium reasoning effort, no private notebook and a 128,000-token native auto-compaction threshold. There is no benchmark limit on model requests or tokens. Docker runs read-only, unprivileged and offline. The game image excludes the grader, witnesses, tests and rollout data.

## Host scoring

| Work | Independent units | Points |
|---|---:|---:|
| Initial fulfillment | Four dockets × qualifying morning appointment, physical seal alignment, timely transfer and actual destination receipt | 16 × 3 = 48 |
| Scoped revisions | Four instruments × two distinct physical returns | 8 × 2 = 16 |
| City handovers | Harbor continuity, clock succession and annulment, two hearings each | 6 × 4 = 24 |
| Closing petitions | Four petitions × ruling, original exhibit and exact scope | 12 × 1 = 12 |

Each atomic unit has one immutable key. An eligible morning appointment can earn credit even if the later transaction fails. Signed late arrivals can earn destination credit but cannot reconstruct earlier alignment or timely transfer. Missing evidence, wrong instruments and copied-but-inapplicable warrants retain their actual outcomes. Gaps, refusals, rejected syntax and implicit empty orders are audited separately. A truncated native campaign is ungraded.

## Implementation and evidence

| Files | Function |
|---|---|
| `world.py`, `registry.py`, `traffic.py` | Topology, public paper trail, instruments, rosters and movements |
| `records.py`, `game.py`, `seat.py`, `transport.py`, `Dockerfile` | Player contract, settlement, isolation and atomic transactions |
| `run.py`, `replay.py`, `scoring.py` | Native harness, deterministic reconstruction and private scoring |
| `controls.py`, `certify.py`, `tests/` | Public-input full-score planner, paired physical reversals, error and recovery tests |
| `audit.py`, `review.py`, `exposure.py`, `export.py` | Native verification, field-by-field investigation, token accounting and public bundle |

[Formal execution and public bundle](../../rollout/s11/) · [Chinese design rationale](DESIGN.zh.md) · [Prior tested edition](https://github.com/sheepyedu/LongWorkMem-Bench/tree/8e37597/tasks/s11)
