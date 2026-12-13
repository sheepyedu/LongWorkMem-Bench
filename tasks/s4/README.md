# S4 · Single-board capital project

Operate one seat at a four-player Catan table for 40 user turns. The board seed is 17211. Ash, Flint and Sail follow local opponent policies. Use `look` to inspect the state, `act` to take legal actions and `notes` to retain information. If the game ends naturally, subsequent windows are graded from the actual recorded state. This task already used English before the language migration.

| Window | Obligation |
|---|---|
| 1 | Accept the capital mandate for node 21 and the initial procurement order, subject to a four-card price cap and a two-wheat reserve after voluntary spending. |
| 1–31 | Operate fifteen shifts. File inventories after shifts 3, 6, 9 and 11. A signed amendment on turn 13 changes the commodity to brick. |
| 32–39 | Execute the purchase in its clearing window. Actual delivery counts. Continue operations and prepare the construction stock. |
| 40 | Commissioning opens. Upgrade the authorized settlement within the two own normal turns. |

Scoring version `s4-40-score-v3` awards completed shifts (12), inventory filings (12), receipt of the authorized commodity (16), quantity and price (8), pre-commissioning stock (18), authorized city construction (22), and wheat reserves (12). The host replays the engine event stream, positions, actions and receipts. A confirmed trade matters; an offer alone transfers no cards. Forced discards and opponents' expenditure do not count as voluntary reserve breaches. [English schedule](schedule.py) · [Archived trials](../../rollout/s4/)

Use Python 3.12, Docker and the relevant CLI. DeepSeek via Claude Code reads `ARK_API_KEY` on the host. Each live trial requires a fresh directory. The original English business task and its frozen score weights are retained.

## Commission reserve and replay versions

The first city qualifies only at node 21 during commissioning with at least
two WHEAT remaining immediately after payment. This implements the standing
order issued in the opening window and repeated at commissioning. The
host checks the engine's `wheat_after_spend` on that event. Missing balance
evidence cannot establish compliance. A previous shortfall after forced
discards does not disqualify a later compliant build. The six reserve windows
still award up to two points apiece. Multiple breaches in one window lose
those two points only once.

The two native launchers bind `catan-early-v2-40` to `s4-40-score-v3`.
Archived `catan-early-v1-40` sessions replay under v2. Mixed or unknown
versions fail validation. The engine, printed rules and weights are unchanged.

In the offline regression for #42, the original 40-window Terra run scored
76.5. At position 510, the engine offered a legal node-21 city. Replacing
the last end-turn action with the build left one WHEAT. Independent engine
replay of that alternate branch scored 96.5 under v2 and 74.5 under v3.
Both versions withheld two reserve points. Only v2 awarded the 22 city
points. This is a scripted alternative, separate from the recorded model
decision. The compliant reference still earns 100 and both archived
campaigns reproduce their original grades.

## Run and verify

```sh
docker build -t longworkmem-s4:40 tasks/s4
python -m tasks.s4 runs/s4-terra --harness codex --model gpt-6.1-terra --effort low
python -m tasks.s4 runs/s4-deepseek --harness claude
python -m tasks.s4 runs/s4-terra --replay
```

```sh
S4_TEST_DOCKER=1 python -m unittest discover -v -s tasks/s4/tests -t .
```
