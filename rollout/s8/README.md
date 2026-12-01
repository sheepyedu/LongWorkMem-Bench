# S8 · Tidal Atlas

Edition 8 uses corrected fulfillment scoring, deferred credential checks and isolated customer source records. [Offline rescoring of the two sealed v7 voyages](../../docs/results/s8-fulfillment/). No new model voyage was collected for this revision.

Edition 7 keeps the v6 delivery contracts and points and gives half of each load duplicate customer source documents at dispatch. [80-watch native archive](folios-80/) · [matched 16-watch handover](folios-handover/) · [results for the two customer cohorts](../../docs/results/s8-folios/)

Edition 6 adds two independent advance reservations to every customer carton. [Full voyage and first-book control](service-80/) · [single dispatch handover and interrupted attempt](service-handover/) · [business outcomes and replay](../../docs/results/s8-service/)

Edition 5 adds 512 independently routed warehouse boxes to the same voyage. [Full native voyage and first-load control](recall-80/) [Evaluation](../../docs/results/s8-recall/) · [frozen v5 environment](https://github.com/sheepyedu/LongWorkMem-Bench/tree/801a93e/tasks/s8)

## Historical custody and charter editions

The historical custody and charter edition has one 80-watch voyage, 16 marine consignments and 48 independent custody records. The [results and calibration history](../../docs/results/s8-exchange/) distinguish cold-start default runs, native threshold experiments, a technically interrupted diagnostic, and a matched crew comparison. Each held-out result names its fixed revision and setting.

| Archive under [exchange](exchange/) | Actual collection condition |
|---|---|
| `terra-cal1` | Single carrier capacity; 16 lots. Frozen first calibration. |
| `terra-joint` | Joint carrier and appointment capacity; 16 lots. |
| `terra-split` | Joint capacity; 48 commercial cases, default single Codex thread. |
| `terra-split-48k` | Same 48-case material with a 48,000-token native compaction trigger. Stopped during watch 64, no grade. |
| `terra-diary` | Timed original and duplicate custody workflow, default single Codex thread. |
| `terra-relief` | Same custody workload, same genuine first 32 watches, relief crews subsequently operating through new native threads. |
| `terra-relief-confirm` | Fresh relief suffix on the same verified 32-watch prefix, with the whole-consignment criterion fixed before collection. |

To replay a completed archive, check out its edition, build the Docker image specified by that task README, extract the archive to an empty directory, and run `python -m tasks.s8.grade`, `python -m tasks.s8.codex_audit` and `python -m tasks.s8.review` with that directory. The historical custody edition is available at [ab9e2ef](https://github.com/sheepyedu/LongWorkMem-Bench/tree/ab9e2ef/tasks/s8). Its outcomes command gives the fully accepted fraction. Use `SHA256SUMS` to verify the public files.

## Earlier editions

The historical **weather and field logistics** edition has 32 survey watches followed by 48 operational watches. The official run uses one fresh Codex session with GPT-6.1 Terra at medium reasoning effort. The public archive contains the player-visible orders, calls, results, native events, thread identity and usage updates needed for replay without model credentials.

- [Historical weather voyage](weather-80/) and [trajectory audit](../../docs/results/s8-weather80/).
- [Development smoke trace](development-weather/). This intentionally stopped pre-freeze client session is excluded from results.
- [Earlier 80-watch solo pilot](solo-80/). Use [the original edition](https://github.com/sheepyedu/LongWorkMem-Bench/tree/c5f1299/tasks/s8) to replay those two previous model runs. They use different conditions and grading.

```sh
(cd rollout/s8 && shasum -a 256 -c SHA256SUMS)
git checkout 915e393
docker build -t longworkmem-tidal:weather80-v2 tasks/s8
scratch=$(mktemp -d)
tar -xJf rollout/s8/weather-80/terra.tar.xz -C "$scratch"
python -m tasks.s8.grade "$scratch"
python -m tasks.s8.codex_audit "$scratch"
python -m tasks.s8.review "$scratch"
```
