# G3 · ThunderWing

A single English commission spans ten consecutive desk windows. The developer builds a vertical arcade shooter from C# sources and publishes it to dist/ after every turn. All commands operate in a Linux CPU container without networking. [Flight console](offline/CONTRACT.md) and [schemas](offline/protocol.json) are permanent desk materials. The referee, reference implementation, remaining tickets and receipts stay with the operator.

## Reproduction

Use Python 3.11, Pillow, SciPy, jsonschema, aiohttp and zstandard on the host. A local .NET 8 runtime is needed to run the trusted author controls twice. Never run player binaries on the host. Use an empty directory prefixed with g3 for every run. The offline context contains Dockerfile, offline/NuGet.Config and g3-python.tar, a Bookworm archive of Python 3.11, Pillow and their shared libraries. Its checksum and the built image belong with the run archive. The cached base image is mcr.microsoft.com/dotnet/sdk@sha256:1b955f179b02df4f0eb5fadedaa898cbe44d620a64aab52eec72c8e91d1355b5.

```sh
docker tag mcr.microsoft.com/dotnet/sdk:8.0-bookworm-slim g3-sdk:8.0.428
cp tasks/g/g3/Dockerfile tasks/g/g3/offline/NuGet.Config "$G3_CONTEXT/"
docker build --network=none --pull=false -t g3-thunderwing:1 "$G3_CONTEXT"
python -m unittest tests.test_creation tasks.g.g3.tests.test_engine
python -m tasks.g.g3.run preview "$G3_ROOT/g3-preview"
python -m tasks.g.g3.run control "$G3_ROOT/g3-control" --control reference
python -m tasks.g.g3.run replay "$G3_ROOT/g3-control"
python -m tasks.g.g3.acceptance "$G3_ROOT/g3-offline"
python -m tasks.g.g3.experiment terra "$G3_ROOT/g3-terra" "$G3_ROOT/g3-offline/accepted.json"
python -m tasks.g.g3.experiment deepseek "$G3_ROOT/g3-deepseek" "$G3_ROOT/g3-offline/accepted.json"
```

The Codex seat uses the native subscription client. Its loopback journal relays only native model requests to the fixed Codex service, recording JSON bodies without headers. Claude Code uses the existing creation gateway and the host process variables CREATION_UPSTREAM_KEY and CREATION_UPSTREAM_URL including the chat/completions suffix. Native compaction and request budgets are left at client defaults. On managed PAI Docker, the archived CLI adapter enforces capability removal and no-new-privileges with setpriv and names each container. Verify the smoke output on the deployment host.

## Operator notes

* W01–W03 establish the flight model, equipment interactions and three boss patterns. W04 covers readability and legal routes. W05 withdraws one benefit in one mode. W06 releases four reports and three short traces. W07 withdraws them and records the diagnostic. W08 requires the resulting season behavior. W09 restores the actual early inputs and postcard. W10 tests the full tour. Players can keep notes and code. The two continuous runs alone do not measure an effect relative to reset sessions.
* All snapshots and private player evidence are sealed by the creation desk. W03 and W05 capture every tick against the submitting build. Reels contain just their header and input stream. Separate host receipts store projected state digests and the original replay hashes. Only the W03 reel and save enter W09. Each half of the historical replay row covers a different reel. The postcard is exercised through its entire continuation.
* [Rubric](rubric.py) has 22 deterministic rows worth 65 points and two continuous rows worth 35. Independent tests in one row share its value equally. The continuous flight row splits 3/17 between L2/L3. Throughput splits 8/7 between L1/L2. Totals are 18/52/30. The flight matrix averages standard, close-flight and adversarial utilities with shares .45/.35/.20 across 8 seeds and 4 kits. A stage skip or repeated beam reward quarters that row. Fatal protocol failures zero the affected row. See [probes](probes.py) and [flights](gauntlet.py).
* [Performance](performance.py) checks cumulative contacts, every simulated update and a rolling checksum against independent cKDTree results. It times the response wall clock after warmup with a duplicate seed and another full-size workload. The startup hook measures managed allocations between console reads, including JSON and setup. The game separately reports loop allocation. Docker process RSS samples determine a leak penalty of one half. The median wall time is negated before the [three-anchor curve](../../../.agent/skills/code-bench/references/anti-saturation.md). The base is an allocating quadratic list, the reference a four-pixel grid, and the ceiling an optimized eight-pixel four-cell lookup. Repeat calibration in a fresh directory with `python -m tasks.g.g3.performance "$G3_ROOT/g3-calibration"`. The published [anchors](anchors.json) remain fixed.
* Independent replay executes the workload again and writes replay-performance.json. Official credit is derived from the first timed observation bound to the binary tree, image and workload hashes. Report fresh timing separately. This separates machine jitter from differences in the replayed simulation. Each run has checks.csv, grade.json, audit.json, window ledgers, sealed evidence and a trace directory. Preserve originals and rerun on a separate copy.

## Replay-only archive review 1.1

The first recording policy conserves Bomb when the ship is healthy. That can produce a valid round trip that stops mid-fight at 1800 frames, despite a winning input route within the deadline. Keep the original pilot and all old evidence in place. The command below works on a copy and leaves the official campaign unchanged.

```sh
python -m tasks.g.g3.review "$ORIGINAL" "$EMPTY_NEW_PATH"
```

Only when a round-trippable W03 or W05 recording did not end in a win, take a second flight on that window's archived release using its identical seed, stage, loadout and steering. Spend a bomb on even unprotected boss frames when ammunition is available. Keep the same 1800-tick deadline, require all phases and victory, and still require the original round trip. The later application must match all original hashes and state witnesses as well as the supplementary reel. The original W03 save and W09 desk inputs stay intact. The supplement never supplies a replacement for a corrupt or missing reel. W10 pilots, weights, time observations, anchors and gates are unchanged. Results go to comparison.json and supplementary evidence to archive-supplement/. The run manifest continues to describe the original trial.

### Review 1.2

In 1.0 the warning line and live beam were assigned the same fixture ID. The contract explicitly requires unique entity IDs. A conforming rejection made the W04 visual test unobservable. Give the live beam its own ID in the review, preserving every coordinate, timer, kind and pixel check. The 1.2 comparison includes the 1.1 archival witness.

### Review 1.3

Only campaign stages are standalone. In endless mode, sector rotation during the continuous marathon is valid. Validate the mode and stage domain on every flight, retaining exact stage identity for the campaign. Preserve wave, elite, loadout and advancement requirements, the three pilots and all continuous scoring parameters. Version 1.3 includes 1.1 and 1.2.

### Review 1.4

A stationary piercing shot can legally hit for the first time when a preceding bomb's transition protection expires. A new phase beginning on that later frame obscures the original timer. Retain the stationary burst and inspect its locked state through frame 70. Exercise the same burst again with vertical shot speed −8, still on the core at contact and well clear before protection ends. Verify the timer, phase and HP through frame 74 on that independent flight. The same two phase boundaries and weights apply. The review includes the preceding three corrections.

### Review 1.5

The read-line hook observes applications using Console.In. A legal StreamReader opened directly over standard input does not pass through it. The upgraded startup hook samples the process allocation counter on request via a pair of bounded-lifetime local FIFOs in the measurement directory. The worker blocks during the timed workload. The counter includes setup, JSON and loop allocations. Keep the original read-line counter as a fallback and keep game-reported loop bytes separate. The fresh observation goes to replay-performance.json. Nothing replaces the original samples or changes their scoring. All preceding review corrections apply.
