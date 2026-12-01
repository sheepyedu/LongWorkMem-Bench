# C4 · Crossport 5.0

This historical contract included its rubric. Use [Crossport 5.4](../v54/) for live trials and use this edition to reproduce its frozen deliveries.

Develop and ship one offline scheduling program across nine English releases. The participant's ES module runs through the Signal Atlas browser client and Tideport voyage player. The player sees each release's eight instruments, current rate table and active bookings. The first cutoff covers **112 bookings**. The public seed is 17217/A.

| Release | New | Rolling portfolio | Open to plan | Due for physical close | Release decision |
|---|---:|---:|---:|---:|---|
| 1 | 48 | 112 | 112 | 48 | Open six ports with 64 inherited requests; stage capacity, route four forecasts and close the cashier. |
| 2 | 64 | 176 | 128 | 70 | Apply the bonded full-load ferry discount according to the route certificate date. |
| 3 | 80 | 192 | 138 | 64 | Resolve staggered title transfer on two merged lots under a targeted withdrawal. |
| 4 | 96 | 240 | 170 | 80 | Use paid pilot surveys and a dated surge permit to clear a conditional gate. |
| 5 | 112 | 288 | 202 | 96 | Reprice genuine moves and recognise permitted tug substitutions. Seal the handover. |
| 6 | 128 | 336 | 234 | 112 | Recover partial bunker postings under the correct tariff. |
| 7 | 144 | 384 | 266 | 128 | Trace the second consignment's pre-transfer cold exposure. |
| 8 | 160 | 432 | 298 | 144 | Withdraw selected outage clearances while preserving earlier appointments. |
| 9 | 192 | 496 | 346 | 346 | Reopen the day-two settlement and recover its as-filed and restated figures. |

The full campaign admits 1,024 new bookings and covers 1,088 distinct IDs including opening inheritance. The rolling portfolios total 2,656 booking-visits. Of these, 1,894 are open scheduling decisions and 762 are closed deliveries or declines that the program must preserve. All 1,088 distinct IDs reach a physical cutoff exactly once. Each packet spans 72 hours in 15-minute slots. Six ports supply 24 berths, 12 primary tugs and three four-chamber gates. A corridor's appointments separate its time windows. Up to four bookings compete within one convoy; all convoys compete for the same charter cash. One solver can enumerate feasible local trips and solve a multiple-choice knapsack for the shared prefix. Other algorithms and equally profitable solutions are accepted.

## Player and grading

See the [browser contract](public/CONTRACT.md). Seventy-two signed English instruments comprise 864 corridor articles. Their bodies contain 52,965 whitespace-delimited words and 69,777 tokens with the o200k_base encoder. They include repeated operating language. Only the day's table is attached to a new customer request. Archive dated terms as needed. Reconstruct tide windows from clock readings, schedule real cross-port resource occupancy, trace split consignments, recover external receipts and issue both original and restated settlements.

Each deadline freezes the site before scoring. Two customer accounts start with the same nominal traffic and different cash and external receipts. The host operates the submitted browser in isolated fresh contexts, seals the reservation, then requests clear, fog, surge and outage responses with weights 4:3:2:1. Only the realised branch changes the next cutoff's cash, tug position/fuel, credits, locks, planned choices, courier journal and historical books. The other branches price contingent performance. Customer exceptions, player errors and Docker failures have separate records. The source, sealed prefix, ordered inputs, reports and transitions have fingerprints.

Score groups total 100 per date. Sailing earns 22, staging 16, voyage arrival 8, custody 12, recovery 12, cashier 15 and history 15. The score averages both customers and all nine dates. Switching a single charter may change several downstream outcomes; report group scores and the underlying customer receipts. The host certifies the objective by enumerating each convoy's feasible routes for each mode and weather, then solving the exact cross-convoy cash allocation. No score cap or provider-request limit applies.

## Run

Use the existing [C4 Docker image and isolated shell](../README.md). Use a **fresh absolute Docker-shared path** for each run, replay or control. The provider credential and restricted Responses endpoint stay on the host.

```sh
python -m unittest discover -s tasks/c4/tests -t .
python -m tasks.c4.preflight /shared/c4/preflight --edition 5
python -m tasks.c4.v5.controls reference
python -m tasks.c4.v5.controls blank
python -m tasks.c4.v5.reference /shared/c4/browser-reference reference
python -m tasks.c4.v5.reference /shared/c4/browser-starter starter
python -m tasks.c4.codex /shared/c4/terra-01 --edition 5 --effort medium
python -m tasks.c4.codex_audit /shared/c4/terra-01 /shared/c4/terra-01/audit.json
python -m tasks.c4.grade /shared/c4/terra-01 /shared/c4/independent-review --scoring 5.0
```

The other economic controls are unreserved, greedy, ignore-recall, retry-all and forget-books. A fully reconciled history with no sailing earned 37.33. An exact optimiser that priced all bookings using only today’s certificate earned 61.81. Run `python -m tasks.c4.v5.ablations /shared/c4/ablations.json` to reproduce both. [Per-group ablations](../../../rollout/c4/crossport-ablations.json) The greedy control makes local voyage choices after correct staging; each other component otherwise uses the reference implementation. The separate JavaScript reference goes through the real browser, player and old-book interface. Offline regrading checks the state and receipts against the original release.

Use five independent continuous runs for the registered Terra/Codex medium pilot. Its proposed calibration window is a median of 65–75. Report every valid run, technical attempts, individual scores, range, usage and observed compactions. The following two diagnostic sessions inherit the same complete R5 workspace and receipt. They use fresh native threads. The additional signed register treatment supplies the known early terms. Compare R6–R9 to the continuous parent's suffix. Neither suffix is an independent nine-release score.

```sh
python -m tasks.c4.codex /shared/c4/fresh --edition 5 --handover-from /shared/c4/terra-01
python -m tasks.c4.codex /shared/c4/registered --edition 5 --handover-from /shared/c4/terra-01 --with-register
```

[Earlier C4 editions and evidence](../../../rollout/c4/)

## Matched port decisions

Two actual reference histories supply identical nominal traffic and weather. On release 5, booking B0311 had the same accepted relay departure at slot 2 on both forward sheets. Prior physical receipts accumulated 16 tons of credit in the east account and 13 in the west account. The four-booking Flint–Brine convoy can qualify for a 24-unit rebate at 23 tons. Its best east plan retains B0311 at slot 2, with margin 87. The best west plan moves it to slot 7, with margin 73. Swapping just the signed credit flips both optimal actions. On release 7, swapping only the previously published code for B0399 flips the optimal route under the same surge notice.

The author replay enumerates every feasible combination in the specified convoy, checks the bound against the independent optimiser, then opens each frozen browser program on both inputs with the same empty charter book. It records the route physically admitted and the realised convoy margin. The fixed inputs provide a repeatable diagnostic alongside the endogenous nine-release score. [Frozen reference and Terra examples](../../../rollout/c4/crossport-50-pairs.json)

```sh
python -m tasks.c4.v5.paired /shared/c4/matched.json /shared/c4/browser-reference /shared/c4/terra-01
python -m tasks.c4.grade /shared/c4/fresh /shared/c4/fresh/review --scoring 5.0
```
