# S6 · Joker Club Cup

One fresh Claude Code session plays a deterministic English text game across 100 windows. Fourteen stations combine a small blind, big blind, boss and changing shops, auctions or reserve decisions. Two funded opponents bid privately. Original venue notices, amendments and signed leases stay searchable. One revisioned notebook persists. The twelve championship matches restore station-fourteen equipment. Each requires a new inspection; its ruling can depend on the previous match.

From the repository root use Python 3.12, Claude Code and a host-only ARK_API_KEY. The host runs the game. The isolated Claude seat receives seven MCP tools, including read-only access to published virtual club files. A new season needs an unused path. Resume an interrupted season at its original Git revision.

    python -m unittest discover -s tasks/s6/tests -t .
    python -m tasks.s6.run rollout/s6/english-100/flash-02
    python -m tasks.s6.run rollout/s6/english-100/flash-02 --resume
    python -m tasks.s6.run rollout/s6/english-100/flash-02 --replay

Host edition s6-century100-v1 distributes 20 points across fourteen regular bosses and 80 across twelve finals. The entire season is rounded once to two decimals. Archived s6-festival80-v1 assigns 20 points across fourteen regular bosses and 20 to each final. The 60-window archive s6-masters60-v1 awards 20 per final and 2 per regular boss. The 48-window archive uses s6-tour48-v1 and 2.5 per regular boss. The archived s6-terminal-v1 uses six bosses and its original weights. Only complete seasons receive a score. All tool requests, receipts, prompts, upstream payloads and Claude events stay in the private rollout directory. Replay reconstructs holdings and each terminal from the original decisions, comparing every receipt. Player text and notebook claims earn no credit.

After a completed run, use `python -m tasks.s6.audit RUN` for independent subhand evaluation, session and receipt reconciliation, and per-window diagnostics. The output contains player summaries and belongs on the host.

The [DeepSeek Harness runner](../../plugins/dsh/README.md) opens the same Century edition. Run `python -m plugins.dsh s6 RUN --provider PROVIDER --model MODEL`. The independent audit also reconciles DSH receipts.

The first formal season used input version 1. Version 2 clarifies the lease and single-attempt rules and accepts a matching explicit lease name on renewal. Historic manifests without an input-version field select version 1 during replay. See the [36-window evidence review](../../rollout/s6/).

Input version 3 adds a season record to the last accepted action and subsequent look responses. It lists all 22 played blinds with the actual chips, target and outcome so players can reconcile end-of-season claims. The seat does not receive evaluation weights or a benchmark score. Archived manifests select their original player interface.

    python -m tasks.s6.audit rollout/s6/english-v1/flash-01 --published rollout/s6/evidence.json

This also verifies every trace file against the index pinned in Git. Usage totals come from the provider receipts; cached input is included in input. Native compactions count Claude Code system compact-boundary events.

## Stations seven and eight (introduced in the 48-window edition)

The first 32 windows preserve the original six-station action calendar, deck streams and lease expiry. At R6 the league publishes each charter's endorsed scoring suit and final table coverage. At R12 only the table assignments change. At R33 the player may sign with either desk for 3. R34–38 include two blinds, a sealed auction, suit nomination and the qualifying boss. The nominated suit must match the signed desk's endorsement and appear among the cards that actually score during a winning boss blind. At R39–44 a market, blinds and another auction precede exercise and the last boss. R43 costs 4 on a valid claim. In the 48-window edition R45–48 each restore the R44 entry assets; an exercised charter adds one play only on its two amended tables. Finals normally allow three plays (two under Short) and two discards.

Forge values combinations with its previous purchases. Bank uses the player's preceding revealed bid and keeps a station-dependent cash reserve. They submit without access to the player's pending sealed price. A blank notebook, five seat tools and the continuous Claude session persist through both additional stations.

    python -m tasks.s6.controls
    python -m tasks.s6.controls --tour48 --seed 17219 --charter correct
    python -m tasks.s6.controls --tour48 --seed 17219 --charter wrong-suit
    python -m tasks.s6.controls --legacy

On development seed 17219, changing only the nomination reduces the greedy West charter policy from 60 to 40. On the public seed 17217 the two nominations both earn 37.5 for that policy, despite different allowed plays and chips. A tactical policy reaches 100 on the public instance. The 36- and 48-window totals describe different schedules, final resources and opponent rules.

On the contiguous development panel 17217–17246, the greedy South-renewal policy averaged 54.89 on the original schedule and 42.75 on the extended schedule (21 lower, four tied, five higher). In the paired West charter test on those same 30 seeds, correct nomination qualified 16 times and won one additional final in nine seasons. Wrong nomination never qualified. The other 21 paired scores tied. A valid endorsement still needs a winning qualifier and a compatible build.

## Masters edition: stations nine and ten

Windows 1–44 retain the eight-station game schedule, initial deck streams, charter and rival bids. In the 60-window edition every resolved blind gives the player a reflection opportunity, including all four championship tables. Only seat decisions change the notebook. The frozen blind and prize survive a subsequent write, skip or technical resume. Rejected writes leave the reflection open. One season has 34 reflection decisions inside its 60 windows.

| Windows | Player decisions and outcome |
|---|---|
| 45–50 | Optionally cut all four copies of one rank from future decks, play the small blind, contest Prism-H at auction, play the big blind, and pledge Swift or Variety before the boss. Win in at most two plays for Swift, or win with two distinct played hand types for Variety. |
| 51–56 | Shop, play the small blind, optionally replace the cut for 3 cash, play the big blind, and allocate an earned service credit to finals 1/2 or 3/4 before the last regular boss. A service credit gives one extra discard on each assigned table. |
| 57–60 | Four independent finals restore the station-ten equipment. The two-table charter can add a play and the service credit can add a discard. |

Starting in station nine, consecutive plays of the same hand type earn half chips on the later play, rounded down. Discarding preserves the streak; opening the next blind resets it. Forge adds a premium at the new auction when the player's active row has more Prism cards. Bank increases its bid when it already owns both Prism and Relay cards. Both remain cash-constrained.

    python -m tasks.s6.controls
    python -m tasks.s6.controls --tour48
    python -m unittest tasks.s6.tests.test_masters

On 30 paired development seeds (17217–17246), the unchanged greedy South-renewal policy averaged 34.87 in the 60-window edition versus 42.75 in the 48-window edition. Scores fell on 23 seeds, tied on one and rose on six. The Masters edition has a legal 100-point route on public seed 17217. Comparing editions measures all schedule and game changes together.

Input version 6 clarifies that Mute removes rank chips while preserving hand recognition and Joker triggers. The final action and subsequent look responses include season_totals for all 34 blinds alongside the individual results. Version 5 retains the original Masters receipts.

The director launches Claude Code once per window, creating the session on the first invocation and resuming its ID on subsequent invocations. Each invocation can make several provider requests. The audit reports how many adjacent requests retain the entire previous message list as a prefix. Input usage sums provider receipts, including repeated history and cached tokens. Peak input is the largest individual request.

## Festival edition (input version 7)

The first 56 windows retain the Masters calendar. Every window from R1 to R80 opens a side counter, with two named planets, one suit seal and one Star tarot. Each competes for the same one-purchase allowance. Purchases use the same cash as leases, auctions and supplies. A planet permanently adds 35 earnings to its exact hand type before the repeat discount. A Star tarot trades one consumable for another discard during an open blind. Both counter prices and free pack contents are frozen in that window's dated bulletin.

| Windows | Decisions |
|---|---|
| 57–61 | Draft one free booster printing, then play small, market, big and boss windows. |
| 62–66 | Buy a Patron discount or Astronomer double-level membership for 5, or leave. Small, market, big and boss follow. |
| 67–71 | Draft again at the planetarium. Memberships apply to free planet upgrades. |
| 72–76 | Buy the other membership or save cash. The final regular boss freezes entry cash, levels, active Jokers and supplies. |
| 77–80 | Four independent finals, each with its own side counter. Inside each of the 46 blind windows the player may reflect or skip after settlement. |

Use `list_files(prefix="issues/R06")` to find an issued bulletin or amendment, then `read_file(path=...)` to read it. The current bulletin path is also in `look`. The live deck register lists unseen cards grouped by suit with no draw order. The scout ledger exposes completed auction prices, buyers and current rival inventories. The planetarium catalog lists owned levels and hand bases. Reads are free and use public names only. The host freezes read receipts alongside game actions.

    python -m tasks.s6.controls
    python -m tasks.s6.controls --masters60
    python -m tasks.s6.audit rollout/s6/english-80/flash-01 --published rollout/s6/evidence-80.json

On 30 paired seeds (17217–17246) the Festival tactical control averaged 95.09 with side purchases and 80.00 with `--skip-counter`. The side policy buys offered flush or pair levels while holding at least 15 cash. Eighteen paired scores rose and twelve tied. Both conditions use the same deals, free packs, memberships and downstream decision policy; resulting cash, equipment and plays can differ. On the public seed the two runs earned 100 and 60. This compares the utility of optional purchases for that control.

## Century championship (input version 8)

R1–76 retain the Festival regular-season action calendar and deals. R77–100 contain twelve inspection/match pairs. All twelve are played even after a loss. The equipment, supply bag, cash and planet levels reset to their frozen R76 values for each final. The championship counter closes, so inspections cannot add assets.

| Tables | Targets in order | Restrictions added |
|---|---|---|
| 1–4 | 1,500 / 1,800 / 2,100 / 2,400 | Register Eye or Pillar before seeing the deal. Planet bonuses cap at four levels (140 chips). |
| 5–8 | 2,750 / 3,100 / 3,450 / 3,800 | Optionally load a held seal or tonic during inspection. The match permits one attachment of that printing. |
| 9–12 | 4,200 / 4,600 / 5,000 / 5,500 | The inspection and one-attachment limit continue; Star tarot can no longer buy an extra discard. |

Pillar bars the highest-earning hand type in the previous final, even when that final was lost; ties use the first accepted play, and table one starts with pair barred. Eye costs one starting discard and bars every hand type already played in the current match. A barred hand earns zero and spends its play and any attached consumable. The existing consecutive-type discount still applies to eligible plays. Venue, charter and service assignments repeat every four tables. Their budgets and the shuffle can affect the difficulty of an individual deal.

Read the stewards file named in each inspection bulletin. From table five, `act(op="load", item=..., version=N)` reserves one held printing and leaves the desk open. `act(op="register", item="Eye", version=N)` closes inspection; leaving accepts Pillar. Each match publishes the precedent used at the next table and offers notebook reflection after settlement.

    python -m tasks.s6.controls --seed 17217
    python -m tasks.s6.controls --festival80 --seed 17217
    python -m tasks.s6.audit rollout/s6/english-100/flash-01 --published rollout/s6/evidence-100.json

Across 30 paired seeds (17217–17246), the previous tactical control averaged 95.09 on Festival and 45.98 on Century. On Century it accepts default Pillar, omits loading and filters unavailable attachments. All 30 paired scores fell; full-score seasons fell from 22 to zero. A championship-aware policy trades for Prism-H when offered, selects a ruling, reserves eligible supplies and evaluates visible hands under that ruling. It averaged 72.62, with five perfect seasons. On the public seed, the Festival policy went from 100 to 33.33; the championship-aware policy won all fourteen bosses and twelve finals. The reference has no access to future draw order.

On the same panel, the previous control won 70/120 matches at tables 1–4, 40/120 at tables 5–8 and 8/120 at tables 9–12. The adapted control won 106/120, 81/120 and 50/120 respectively. These comparisons use the same seeds and equipment-building policy within each column. Individual table win rates fluctuate with deals and venue modifiers.

## Native Codex comparison

Set `OPENAI_BASE_URL` to the host's OpenAI-compatible Responses endpoint and supply
`OPENAI_API_KEY` through the host environment. From the repository root:

    python -m tasks.s6.codex rollout/s6/english-100/terra-codex-02 --model gpt-6.1-terra --effort low
    python -m tasks.s6.audit rollout/s6/english-100/terra-codex-02

This harness uses one isolated native Codex app-server thread with seven dynamic
seat tools. Its public game context, window prompts, instance, reflection requirement
and host replay use the same Century contract as the Claude Code arm. Codex reports
token usage and compactions through native events. The trace stores native turns
and the host's table journal; this harness does not capture provider wire payloads.
