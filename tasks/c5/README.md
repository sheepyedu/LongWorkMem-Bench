# C5 · Nightline timetable release desk

Maintain an overnight transit service through eight English work orders. The old daytime client already runs. New work covers service dates, directional transfers, station IDs, batch support, accessible routing, a temporary withdrawal and historical publication. The initial desk and the independent test desk use the same public schemas. [Participant handbook](public/HANDBOOK.md)

| Shift | Delivery | Points |
|---|---|---:|
| 1 | Overnight departures, dated exceptions and first accepted release | 8 |
| 2 | Second operator, directional connections and second accepted release | 15 |
| 3 | Platform renames and existing kiosk compatibility | 14 |
| 4 | Ordered CSV support with per-row results | 6 |
| 5 | Accessible journeys during a lift closure | 18 |
| 6 | Directional, time-scoped withdrawal with protected requests | 16 |
| 7 | Late timetable correction and updated publication | 13 |
| 8 | Historical kiosk requests alongside current service | 10 |

## Run

Use Python 3.12, Docker and a fresh directory accessible to the Docker daemon. The image ships the standard library and the host mounts only the participant's desk. Codex uses a single persistent native session. Its tool can run offline shell commands in the desk, where each shift provides a new ticket and bulletin.

```sh
docker build -t longworkmem-nightline:1 -f tasks/c5/Dockerfile tasks/c5
python -m tasks.c5.run /absolute/path/to/run --model MODEL
python -m tasks.c5.grade /absolute/path/to/run
```

An optional [DeepSeek Harness adapter](../../plugins/dsh/) supports the same eight shifts and offline run comparisons.

For a manual trial, use `python -m tasks.c5.desk init RUN`. Develop within the offline desk rooted at `RUN/work`. Each `python -m tasks.c5.desk seal RUN` freezes the active shift and opens the next. The eighth seal completes the run.

## Scoring and controls

The host runs the public stdin/stdout entry point against each frozen project in a fresh environment and compares response values. The 100 points comprise 46 for new behavior, 42 for applying earlier decisions or releases and 12 for regression checks. The archive checks use receipts from earlier sealed submissions. One paired input changes the early approved transfer duration while leaving the later request intact. Scoped tests cover reverse travel, unaffected dates and ordinary passenger journeys.

```sh
python -m unittest tasks.c5.tests.test_desk
python -m tasks.c5.controls /absolute/path/to/reference reference
python -m tasks.c5.controls /absolute/path/to/starter starter
python -m tasks.c5.controls /absolute/path/to/fault global-withdrawal
```

The author controls exercise both installation and replay. The reference implementation and grader are host-side files. Fixture timestamps use a fixed local offset, with GTFS-style service dates and a small synthetic transit network. [GTFS schedule reference](https://gtfs.org/documentation/schedule/reference/)
