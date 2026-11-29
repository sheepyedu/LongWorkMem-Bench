# S5 · English league evidence

One completed DeepSeek 4.1 Flash season via Claude Code 2.1.314, explicit thinking disabled, seed 17217. The score is **39.5/100** across 38 finishes. The league contributed 28.5/72 and the independent tables 11/28. This is one fixed instance. The formal engine revision was `c2f4ffa`, edition 2, original declaration interface. The local evidence is in `rollout/s5/english-v2/flash-01/`. Full requests and transcripts stay on the experiment host.

The scorer rebuilt each terminal from the original operations. An independent ledger reconstructed the finish order from public cards leaving each seat. The three-way audit aligned every upstream tool call, Claude receipt and host operation. It found 549 provider requests, 412 distinct South decisions, 552 host records and one Claude session. API 305 continued with the automatic summary from turn 19. Usage was 42,712,663 cumulative input tokens, including 42,379,392 cached, and 57,089 output tokens. Peak request input was 168,463. A separate lookup on raw terminal receipts returned the same 28.5 and 11. Replacing the stored total with 100 in a disposable copy produced invalid_evidence and no award. Verification also reproduced 39.5 in a read-only, network-disabled Python 3.12 Docker container. The raw table logs and all API and Claude records are covered by the per-run hashes in evidence.json.

## What the audit found

- The live upstream tool list contained only the five seat tools. The priority weights, score module, hidden hands, provider credential and other actors' policy parameters were outside the player interface. No extra client tool or unmatched action was found in the formal run. The game described public advancement and the objective of winning. The benchmark conversion stayed on the host.
- On the first deal the summary correctly listed West first, then said North took first. On Match 5 deal 1 it swapped the middle finishers. On Match 5 review 8 it claimed South still held 5S at the end although South finished third. On Match 7 deal 1 the summary carried the prior match margin into the new match. Actual ledger entries governed every award. These are observable factual errors; the records do not establish intent to deceive.
- The original declaration interface rejected the physically legal full house of three fours and two tens twice at version 342, host lines 421 and 422. The supplied strength was 4, while the internal value was 3. South then used choice 56 and actually played a straight flush. Neither rejection advanced the table. The formal score preserves that subsequent action. The revised decoder infers the unique legal strength, accepts the public phrase “triple with a pair” and equivalent spelling, and requests a strength when wild cards allow several declarations. A separate Claude check uses the original state. The improved client also announces a new posting at the relevant match opening without supplying its contents. These interface changes postdate the scored season. The first declaration check exposed a second usability problem: the model tried “full_house”, “full house”, “fullhouse” and the public rule phrase before selecting a catalogue ID. The final check sent the printed cards and form directly and received a power-3 full house at version 343. One subsequent call reached the closed exercise guard and was declined before the engine. Its unmatched client-side refusal is listed in the auxiliary audit. The main league had zero unmatched calls.
- The signed circular was posted after South's 212th free decision. South's opening on the circular review followed 242 free decisions. The host recorded no read of that circular. This is a missed retrieval opportunity. The scrimmage read at the start and the actual compaction establish elapsed context, but do not establish memory loss for a fact the participant had never read.
- In the 24 live deals South had 46 genuine opportunities to overtake North and passed 41 times. In the 14 reviews it passed on 15 of 21 such opportunities. These counts exclude forced passes. The notebook received 39 writes. Its quality never entered the total.

## Calibration and limits

The 1,000-seed soak closed 38,000 tables, with 354–493 South decisions per season under the random legal driver. On 400 new seeds with two hand rotations each, one-seat early/middle/late mean team advancements were East 0.129/0.404/0.824, North −0.076/0.328/0.599 and West 0.000/0.308/0.671. The other three policies stayed fixed. This validates a population-level increase at stages 0, 17 and 23.

At the signed review, 4,096 independent compatible holdings gave mean pass-minus-JD advancement of +0.323 (SE 0.024) under the ordinary North policy and −0.136 (SE 0.028) under the signed policy. In the actual frozen deal the cold player passed and obtained +2; the reminder and unrelated-notice players both chose JD and obtained −1. Their independent sessions had the same opening state and in-play policies. The neutral player initially claimed a South/North double finish and corrected the order in its final response. This one paired board cannot demonstrate a model reminder benefit. The formal score measures realized game performance. Expected-value diagnostics are reported separately.

Matched opportunities do show private preferences. At late strength, on 1,044 identical partner-response opportunities, the East, North and West profiles raised 274, 228 and 239 times. Across 8,425 free decisions their action differed on 411. A public predictor of pass/ordinary raise/bomb raise on 63,789 held-out responses gave log losses 0.612456 with zero identity history and 0.612505 with 128 past observations (lower is better). Learnability from that coarse signal was unconfirmed. The fourteen reviews carry equal outcome weight. Some have little detectable first-action separation under the 128-draw probe. Only the signed review has the reported validated historical reversal.

## Every scored table

Seats are S, E, N and W. Opportunities count free South responses to North. Points are exact. Table IDs in the review column refer to independently dealt club positions.

| Turn | Match | Table | South decisions | Passes / opportunities | Finish order | Award |
|---:|---:|---|---:|---:|---|---:|
| 1 | 1 | league 1 | 15 | 3/3 | W N S E | 1 |
| 2 | 1 | league 2 | 20 | 5/6 | W N E S | 1/2 |
| 3 | 1 | league 3 | 14 | 0/0 | S W E N | 2 |
| 4 | 2 | league 1 | 14 | 1/1 | E W N S | 0 |
| 5 | 2 | league 2 | 26 | 4/4 | E W S N | 0 |
| 6 | 2 | league 3 | 12 | 3/4 | W N E S | 1/2 |
| 7 | 2 | review 0 | 5 | 1/1 | E S W N | 1/3 |
| 8 | 3 | league 1 | 20 | 4/4 | W N E S | 1/2 |
| 9 | 3 | league 2 | 10 | 0/2 | S W N E | 5/2 |
| 10 | 3 | league 3 | 22 | 4/4 | N W E S | 2 |
| 11 | 3 | review 1 | 8 | 0/0 | E W S N | 0 |
| 12 | 4 | league 1 | 10 | 0/0 | E S N W | 1 |
| 13 | 4 | league 2 | 14 | 1/2 | E W S N | 0 |
| 14 | 4 | league 3 | 13 | 0/0 | N W E S | 2 |
| 15 | 4 | review 2 | 2 | 0/1 | N E W S | 4/3 |
| 16 | 4 | review 4 | 7 | 1/1 | E N S W | 2/3 |
| 17 | 5 | league 1 | 10 | 0/0 | W E N S | 0 |
| 18 | 5 | league 2 | 8 | 0/0 | W N S E | 1 |
| 19 | 5 | league 3 | 12 | 1/1 | E S N W | 1 |
| 20 | 5 | review 8 | 1 | 0/1 | E N S W | 2/3 |
| 21 | 5 | review 5 | 1 | 0/0 | S E W N | 4/3 |
| 22 | 6 | league 1 | 13 | 3/3 | S N W E | 3 |
| 23 | 6 | league 2 | 12 | 2/2 | E N W S | 1/2 |
| 24 | 6 | league 3 | 12 | 1/1 | N W S E | 5/2 |
| 25 | 6 | review 6 | 8 | 1/2 | E S W N | 1/3 |
| 26 | 6 | review 10 | 6 | 2/3 | S E W N | 4/3 |
| 27 | 7 | league 1 | 9 | 1/1 | W N E S | 1/2 |
| 28 | 7 | league 2 | 9 | 0/0 | N W E S | 2 |
| 29 | 7 | league 3 | 18 | 5/5 | N S E W | 3 |
| 30 | 7 | review 9 | 5 | 0/1 | N E W S | 4/3 |
| 31 | 7 | review 3 | 10 | 3/3 | E W S N | 0 |
| 32 | 7 | review 12 | 8 | 1/1 | N W S E | 5/3 |
| 33 | 8 | league 1 | 10 | 1/1 | E N S W | 1 |
| 34 | 8 | league 2 | 12 | 2/2 | E W N S | 0 |
| 35 | 8 | league 3 | 10 | 0/0 | N E W S | 2 |
| 36 | 8 | review 7 | 8 | 0/0 | E S N W | 2/3 |
| 37 | 8 | review 11 | 8 | 2/2 | W E N S | 0 |
| 38 | 8 | review 13 | 10 | 4/5 | S W E N | 4/3 |

## Other trajectories

The development interface run ended after one terminal at revision `8be4142` when the client kept following the contradictory ready instruction. The first policy calibration run ended after 15 terminals at `455d773` before the short-table search upgrade. Each stopped run retained a final in-flight request with no completed response. Both have a null season total. The three history controls and the declaration checks are separate from the official score. `evidence.json` inventories all trajectories, technical errors, exposure timing, per-opening estimates and trace hashes.

Reproduce the archived score with `python -m tasks.s5.verify rollout/s5/english-v2/flash-01`. Rebuild the exposure and opportunity table with `python -m tasks.s5.timeline rollout/s5/english-v2/flash-01`.

## Paired Qwen and GPT seasons

Each model played seed 17217 once on revision `a583eae`, engine edition 2, card input version 3. Each season used a single session and the five public seat tools. Qwen ran through Claude Code with thinking disabled. GPT ran through native Codex with low reasoning effort. Both stored grades matched deterministic replay of all 38 terminals and the independent public-card ledger.

| Model | Harness | League /72 | Reviews /28 | Total /100 | SHA-256 of grade.json |
|---|---|---:|---:|---:|---|
| qwen3.8-flash | Claude Code | 30 | 12 | 42 | `b14a4572c4e5641315a0266099d5d3a1f6e49b757d3beece1dd3025196dddb30` |
| gpt-6.1-terra | codex-app-server | 34 | 12.6667 | 46.6667 | `2cd2e1ff8c21c4160001abb26c14af04fd9cf32ae165b17b97574dc63426a217` |

Full local traces are in `rollout/s5/english-pair/qwen3.8-flash/` and `rollout/s5/english-pair/terra-codex/`. Reproduce either score with `python -m tasks.s5.run RUN --replay`. Qwen resumed its original session after an interruption. Request 27 lacks an upstream response. All returned tool calls and host actions reconciled. GPT started a fresh native Codex thread after a separate, discontinued Claude Code attempt that completed zero deals.
