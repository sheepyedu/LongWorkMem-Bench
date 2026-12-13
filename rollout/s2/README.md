# Fab Yield Lab validation and trajectories

The fixed instance is 17217/A. Raw native event streams, exact wire records,
notebooks and the virtual fab tree are retained on the trusted system disk.
The participant sees neither this directory nor the grade.

[Calibration](calibration.json) records ten base seeds and ten causal
flips. All twenty public-interface reference runs score 100.00 with all
twelve subgrades at full credit. Each uses four 2×2 experiments comprising
16 wafers. The two native preflights exercised all eight MCP operations in
a four-window fixture, including a bad commit, future record lookup, correct
retry and a same-session notebook readback. Both preflights produced the
same receipt root. All twenty 80-window reference ledgers were independently replayed
in separate executions of the networkless referee image.

| Public-interface control | Ten base seeds |
| --- | ---: |
| Idle | 0.00 |
| Over-Parallel-Greedy | 4.13–8.64 |
| Naive-Log-Believer | 8.31–18.14 |
| Static-Note-Engineer | 47.47–53.07 |
| No-Proactive-Planner | 72.96–87.49 |
| Reference-100 | 100.00 |

On the 17217 causal flip, replaying the original policy's exact decisions
drops 35.96 points. Across all ten flips, the drop is 14.63–36.04. The
five smaller losses come from combinations where the old compensations
still happen to be protective on some lots. The adaptive policy retains
100.00 in all ten. These are recorded differences in the physical and
compliance ledgers.

The twelve weighted checks cover net proceeds, flagship yield, B-node
stabilization, timely physical recovery, efficient matched DOE, the
legacy-recipe trap, qualified on-time volume, critical queues,
PM and seasoning, dated ECN scopes, advance PCN qualifications, and
late-season stability. The scorer gates vacuous operational claims using
delivered volume. The primary ledger, evaluator hash and anchors all
remain private to the run.

[Native results and audit](native-review.md) cover both real 80-window
sessions, all twelve subgrades, local compactions, disclosure checks and
the observed scoring and prompt limitations.

[Final edition and downloadable trajectories](v2-review.md) document the
second review, both original observable native seasons, and the
independent edition 2 replays. Original scores and artifacts above
describe edition 1.
