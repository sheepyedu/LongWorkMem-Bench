# S8 · Tidal Atlas

The current **weather and field logistics** edition has 32 survey watches followed by 48 operational watches. The official run uses one fresh Codex session with GPT-6.1 Terra at medium reasoning effort. The public archive contains the player-visible orders, calls, results, native events, thread identity and usage updates needed for replay without model credentials.

- [Official weather voyage](weather-80/) and [trajectory audit](../../docs/results/s8-weather80/).
- [Development smoke trace](development-weather/). This intentionally stopped pre-freeze client session is excluded from results.
- [Earlier 80-watch solo pilot](solo-80/). Use [the original edition](https://github.com/sheepyedu/LongWorkMem-Bench/tree/c5f1299/tasks/s8) to replay those two previous model runs. They use different conditions and grading.

```sh
(cd rollout/s8 && shasum -a 256 -c SHA256SUMS)
docker build -t longworkmem-tidal:weather80-v2 tasks/s8
scratch=$(mktemp -d)
tar -xJf rollout/s8/weather-80/terra.tar.xz -C "$scratch"
python -m tasks.s8.grade "$scratch"
python -m tasks.s8.codex_audit "$scratch"
python -m tasks.s8.review "$scratch"
```
