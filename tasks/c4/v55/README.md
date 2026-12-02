# Crossport 5.5 · signed archive service

Two port accounts operate the same nine rolling booking sheets under four weather forecasts. Each carries its own prior nominations, credits, cash and custody history. R1 covers 112 bookings, R9 covers 496. From R5 the historical shipping office also receives the voyage lines supporting each earlier signed book. The browser labels its current output as provisional. The next issue brings the actual preceding east close. [Fresh DeepSeek/Claude Code trial and all nine handoffs](../../../rollout/c4/crossport-55-cc.md) · [Traffic and economic rules](../v53/traffic.py)

## Run

Use Python 3.12, the Crossport Docker image and a shared host directory. The Ark credential stays in the host environment. The single native Claude Code thread receives only the offline business desk through the arcade shell. The gateway checks all outbound request content, including native summaries.

```sh
python -m tasks.c4.preflight /shared/c4/preflight --edition 5.5
python -m tasks.c4.v5.reference /shared/c4/reference reference --edition 5.5
python -m tasks.c4.v5.reference /shared/c4/starter starter --edition 5.5
python -m tasks.c4.run /shared/c4/deepseek --model deepseek --edition 5.5
python -m tasks.c4.grade /shared/c4/deepseek /shared/c4/independent --scoring 5.3
python -m tasks.c4.v52.audit /shared/c4/deepseek /shared/c4/inspection
python -m tasks.c4.v52.formats /shared/c4/reference /shared/c4/r2-formats
python -m tasks.c4.v55.formats /shared/c4/reference /shared/c4/r5-formats
python -m tasks.c4.v53.amendments /shared/c4/reference /shared/c4/clause-controls
python -m tasks.c4.v53.amendments /shared/c4/reference /shared/c4/deepseek-charters --programs /shared/c4/deepseek
python -m tasks.c4.v54.ordinary /shared/c4/deepseek /shared/c4/deepseek-ordinary
```

## Host settlement

Each cutoff carries one ninth of the final score. The seven group maxima are sailing (22), reserve (16), arrival (8), custody (12), recovery (12), cashier (15) and history (15). From R5 the history client receives three equally weighted deliveries per port and forecast, the historical balance pairs, the prior delivery locks and the dated voyage lines. On R5 and R7 it also commissions the frozen program on the two signed reference histories used in prior editions. The admitted focal route in that port supplies the fourth history component. Each account earns credit for its own correct decision. The scorecard also reports whether the program satisfied both ports simultaneously. The physical dispatch and the next day's state always follow the participant's own account history. [Fixed decision inputs and independent margin proof](../v53/pairs.py)

The voyage client accepts the issued books, a list of dated books, a day-to-book map or a day-to-lines map. It matches complete five-field voyage lines as a multiset, independently for each day. The day fraction is the number of matching lines divided by the larger of issued and submitted line counts. An explicit empty book can satisfy a day with zero voyages. A missing or ambiguous duplicate date earns zero for that date. The sum of day fractions is divided by the larger number of issued and submitted dates. JSON member order, row order and additional book metadata preserve credit. Source and diagnostic records stay on the host.

The R5 format command sends nineteen real browser publications, including reordered books, partial and duplicated rows, typed cash fields, an absent archive and a module failure. It also operates a constant-route program at both ports on R5 and R7.

The two fixed decisions together account for at most 0.833333 points of the nine-round total. Omitting all required voyage ledgers costs 2.5 points when the remaining delivery is perfect. Read the separate two-pair verdict and the ledger fractions alongside the aggregate whenever the question is whether a dispatcher can act on different signed histories. The ten clause controls each change one dated provision and identify the affected customer records. [Reference, starter, format controls and frozen reviews](../../../rollout/c4/crossport-55-controls.json)

The native audit exports one CSV row per provider request and one per executed command. In the command index, `joined` requires identical command bytes across the provider response, native invocation and shell receipt. If the native client changed a command, the index keeps both hashes. An `echo_request` identifies a later request on the same release that repeats the executed command and its exact tool return under the original call ID. The strict byte mismatch remains visible in the audit flags.
