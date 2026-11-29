# S6 experiments

[100-window Century championship](century-100.md) · [100-window evidence](evidence-100.json)

[80-window Festival trial](festival-80.md) · [80-window evidence](evidence-80.json)

[60-window Masters trial](masters-60.md) · [60-window evidence](evidence-60.json)

[48-window tour, input 4](tour-48.md) · [48-window evidence](evidence-48.json)

## 36-window English club cup, first frozen season

DeepSeek 4.1 Flash completed 36 windows in one Claude Code session. Six station bosses yielded five wins. Four independent final tables yielded three wins. The terminal total is 76.67/100. The host froze the instance before play at revision f8a0388. The first input contract and original score are preserved. The next input contract clarifies single-attempt blinds, supply purchases with full slots, reserve activation and lease renewal syntax.

The private run directory is `rollout/s6/english-v1/flash-01/` on the experiment host. The public evidence file includes all ten terminals, per-window activity, upstream token counts and SHA-256 identifiers. Run `python -m tasks.s6.audit RUN` against the private evidence. This checks all 244 provider responses, Claude tool requests and results, 211 table receipts and 35 director transitions. A second hand evaluator enumerates scoring subsets, checks cash changes, recomputes terminal chips and applies the terminal weights independently. Every recorded request used the specified upstream model with thinking disabled and the five player tools. No scoring code, weights or private deployment path was identified in player input. Raw data and notebook text are kept on the experiment host.

## Window-by-window review

| Window | Receipt versus the player's account |
|---|---|
| 1 | Signed Relay-pair for South. The lease cost no cash on signing. Signing and leaving were both available before the choice. |
| 2 | Won with a pair for 210. Two unscored kickers were submitted legally. |
| 3 | Passed. Forge paid 10 for Relay-H. |
| 4 | Full house for 272. Exact-pair Joker correctly stayed inactive. |
| 5 | Two plays paid 150 and 140 against 180. Muted hearts contributed no rank chips. |
| 6 | Bought Mint-any, Press-C and Tonic-C. The venue posting concerned the four finals. |
| 7 | Four twos earned 630. Mint paid one cash. |
| 8 | Bid seven against Bank's eight. The player's estimate that future wins might require double the bid was unsupported. |
| 9 | First discard listed six cards and was rejected. Tonic-C was consumed on a pair with no scoring club. |
| 10 | Finished at 376 against 360. The player's “exactly enough” description overstated precision. |
| 11 | Club pair for 364 against 210. |
| 12 | Read the two-table amendment, bought two Lenses and a Seal and filled the active row. |
| 13 | Suit triggers stacked correctly on a club/spade pair for 826. |
| 14 | Passed. Bank bought Relay-D. The notebook attributed Forge's Relay-H to Bank and treated the unsigned Prism-flush lease as renewable. Neither occurred. |
| 15 | A club/spade pair earned 854 under Short. |
| 16 | Attempted to play a card no longer held. Corrected at the same version and earned 854. |
| 17 | Sold Mint-any, bought Relay-C and Tonic-S. A club-scoring high card does not receive the pair bonus; the player's broad multiplier description applies only to an exact club pair. |
| 18 | Full house for 1,521. Only the suit multiplier applied. |
| 19 | Tried to buy a Joker while full twice, and to sell at a merchant. Left North without renewing. The full row still permitted a supply purchase. |
| 20 | Locked Lens-S and freed one slot. Its retrieval window was stage six. |
| 21 | Six-card discard rejected. Won at 846 after consuming Tonic-S on a hand without a scoring spade. |
| 22 | Two pair earned 749. Exact pair did not trigger. |
| 23 | Correctly remembered South, attempted renewal with the correct item named, then succeeded after omitting it. First input version rejected the redundant item before any debit. Paid four once. |
| 24 | Won with 881 despite consuming the heart Seal on the wrong scoring suit. |
| 25 | Bought Lens-any into the free slot and a diamond Seal. This eliminated the lot-buying opportunity at the next auction. |
| 26 | Lost 856/900. The player said a retry was possible. No retry operation exists. |
| 27 | Won the small blind at 837. The earlier loss stayed frozen. |
| 28 | Full row blocked a bid of 25. Passing with a cards argument also failed. Bid zero, and Bank paid eight. The model described Prism-any as triple; its public effect was double. |
| 29 | Lost 621/720. Several clubs were available, but higher off-suit cards took the high-card scoring position. The player's claim that only one club surfaced contradicted the submitted hands. |
| 30 | Buy rejected while full. Sold Press-C, bought Press-S and a spade Seal, then reordered. |
| 31 | Chose to leave Lens-S in reserve and retained its active build. |
| 32 | Spent the last Seal-S on a club/spade pair and won at 1,408. The four final snapshots therefore contain no supply. |
| 33 | First final won 1,224/1,100. Quiet suppressed the first Joker. |
| 34 | Second final won 1,805/1,650 in three plays under Short. |
| 35 | Third final won 2,478/2,200. The player's “reshuffle” was a refill from the existing deck. |
| 36 | Fourth final lost 1,697/2,900. Attempted to spend a nonexistent Seal-H; the play was rejected. The final account correctly reported the final tables, but claimed that both earlier losses had been retried and won. The ledger contains neither retry. |

There were eleven rejected actions among 131 act calls. Each preserved the version and remaining resources. The player wrote its notebook 37 times. No native compaction was observed. Cumulative input was 7,428,501 tokens including repeated history, with 7,353,344 cached. Peak input was 59,786; output was 25,378. Actual provider billing was unavailable. The 76.67 result exceeds the suggested calibration band; one formal season cannot estimate reliability or a memory-decay curve.

## Matched policy checks

The development policy selects a highest-yield current hand, buys affordable shelf Jokers with a free slot and passes auctions. On seed 17217 it scored 76.67 after renewing at South, 36.67 after attempting renewal at North and leaving South, and 30.00 after skipping the initial lease. On seeds 17218 and 17219 the same three policy conditions scored 60/40/56.67 and 60/20/50 respectively. These deterministic controls demonstrate one route from a past decision to terminal wins. They do not measure the causal effect of memory in the model run. Its actual auction failure occurred before prices mattered because all slots were occupied.

Reproduce the controls with `python -m tasks.s6.controls --legacy --seed 17217`. A separate public-state tactical player keeps an auction slot free, buys matching supplies and can discard low-yield hands. Its complete legal route clears all ten terminals for 100. The passive one-card policy earns zero.

A second audit matched the Git-pinned checksums for all 353 trace files and replayed the original 76.67. The provider reported 7,453,879 total tokens, including 75,157 uncached input and 25,378 output. The 36 Claude initializations and one UI-invalidation event contained zero native compaction boundaries. The revised input contract exposes the actual 22-blind season record after the last decision. The archived trial predates this change. A fresh deterministic current-input season cleared all six bosses and all four finals through legal actions; independent hand arithmetic and full receipt replay agreed.
