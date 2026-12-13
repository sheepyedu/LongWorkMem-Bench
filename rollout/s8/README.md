# S8 · Tidal Atlas

The official task is the [v8 continuous 80-watch voyage](../../tasks/s8/). Its published results are offline rescores of two v7 trajectories. Each input directory contains the immutable native transcript (`terra.tar.xz`) and its original `grade.json`.

| Rescoring input | Collection condition | v8 rescore |
|---|---|---:|
| [folios-80](folios-80/) | Independent 80-watch v7 voyage | 64.1110 |
| [folios-handover](folios-handover/) | Shared 64-watch prefix from v6 and a fresh v7 dispatch crew for the final 16 watches | 67.1402 |

From the repository root:

```sh
(cd rollout/s8 && shasum -a 256 -c SHA256SUMS)
python -m tasks.s8.rescore_v7
```

[Rescoring report and per-object changes](../../docs/results/s8-fulfillment/)
