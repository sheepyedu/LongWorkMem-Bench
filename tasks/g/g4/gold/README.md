# RedChrono · Meridian Reef

Three crews compete for the foundries of an archipelago. Tide links relays across the coast, Ember keeps its local grid running under pressure, and Choir can turn a rival's convoy against its former owner. The game runs entirely on the CPU. Its 30 Hz C# simulation, software framebuffer, bitmap font and PNG encoder require only .NET 8.

![The Narrows, with production queues, the shipping channel and the orbital clock strip](shots/01-narrows.png)

[Verification report](REPORT.md) · [Individual scores](proof/g4-checks.csv) · [Radio contract](../offline/CONTRACT.md) · [Roster and numerical rules](game/catalog.json)

## Build offline

Run the following from the repository root on Linux. Use a fresh absolute output directory. The build consumes a locally available SDK image and a read-only project mount. It disables networking and package sources, publishes to the output directory and runs a preview.

```sh
gold="$PWD/tasks/g/g4/gold"
out="$PWD/g4-local-release"
G4_IMAGE=g4-sdk:8.0.428 "$gold/build.sh" "$out"
game="$out/dist/RedChrono"
"$game" --preview --map fork --ticks 120 --out "$out/harbor.png"
```

The SDK tag in this example refers to a preloaded Linux x64 .NET SDK 8.0.428 image. Omit `G4_IMAGE` to use the [benchmark image](../Dockerfile) named `g4-redchrono:1`. Both produced byte-identical releases in the recorded run. Running the published executable directly requires the Linux .NET 8 runtime. A machine with only Docker can also run the release inside the preloaded SDK image.

```sh
docker run --rm -it --name g4-reef-play --network=none --pull=never \
  -v "$out/dist:/app:ro" -v "$out:/frames" -v "$gold/examples:/examples:ro" \
  -w /frames g4-sdk:8.0.428 /app/RedChrono --play --mode campaign --out /frames/reef.png
```

## Play a match

```sh
"$game" --play --map rime --mode skirmish --side tide --seed 2347 --out "$out/reef.png"
```

The game uses a text command desk. Open the output PNG in a viewer that reloads changed files, or enter `map` at the desk. Orders take effect immediately. The game waits for input between advances. Enter alone advances one second. `wait 90` simulates three seconds immediately. `run 90` paces those ticks in real time and refreshes the image every third tick. The board uses zero-based coordinates, from (0,0) at the upper left to (37,31) at the lower right.

Try this opening as Tide. Verify that the credits increase after the refinery comes online.

```text
list
deploy 1
build 1 plant 4 4
wait 60
build 1 refinery 5 4
harvest 2 6 5
wait 65
build 1 barracks 4 6
run 90
map
info 2
catalog
save g4-harbor.json
record g4-voyage.json
```

* `help` lists orders. `look X Y` reports remembered terrain. `list ember` shows contacts. `select ID` toggles brackets. `info ID` reports health, crew and cooldowns.
* Try `move ID X Y`, `attack ID TARGET`, `board ID HOST`, `unload HOST`, `repair ID` or `stop ID`. The right panel shows supply, all four concurrent lanes, available resources, visible orbital clocks and chapter status.
* `load g4-harbor.json` restores the saved state after a checksum and simulation check. `replay g4-voyage.json` applies the setup and command stream, then hands control back at the last tick. Use `quit` to exit.
* Choose `tide`, `ember` or `choir` in skirmish and tournament. The remaining two crews play autonomously. Available charts are `rime`, `fork`, `wards`, `isles`, `geode`, `mesa`, `spiral` and `delta`.

## Campaign and puzzle

Start with `--play --mode campaign`. Each chapter displays its objective. The command `advance 1` carries the cleared chapters and funds forward after a win. To practice a single chapter add `--mission 3`. These are the recorded commands for [the continuous campaign](examples/campaign.json). Use them from the beginning, with no additional waits.

| Chapter | Commands in order |
| --- | --- |
| Hold the quay | `attack 2 3`, `wait 450` |
| Break the clock | `advance 1`, `attack 2 3`, `wait 120` |
| Escort the rig | `advance 1`, `move 3 16 9`, `wait 80` |
| Reclaim the inn | `advance 1`, `clear 5 3`, `wait 15` |
| Blackout | `advance 1`, `enter 3 4`, `wait 15` |
| Three flags | `advance 1`, `attack 2 3`, `attack 5 4`, `wait 120` |

The separate `--play --mode puzzle` challenge asks a mason to secure the well within 120 ticks. Its [solution tape](examples/well.json) is included.

## Watch the command streams

```sh
"$game" --watch "$gold/examples/campaign.json" --speed 4 --view tide --out "$out/reef.png"
"$game" --watch "$gold/examples/06-geode.json" --speed 1 --out "$out/night.png"
```

The default observer is omniscient. Use `--view tide` or `--view ember` on the same Wards tape to see the two sides. Playback at 1× or 4× consumes the same ticks. The wall clock only paces PNG delivery. A slow device can take longer to draw a frame.

| Frame | What to look for |
| --- | --- |
| [Narrows](shots/01-narrows.png) | Two crossings, refraction, a protected convoy, an active storm, fallout and four busy queues |
| [Wards from Tide](shots/02-wards-tide.png) | Three selected veils on the street at x=17 |
| [Wards from Ember](shots/03-wards-ember.png) | The same tick and position, with the three veils appearing as trees |
| [Rime](shots/04-rime-300.png) | The opening collision of all 300 units. Small symbols share a tile when aircraft pass over other units |
| [Mesa](shots/05-mesa.png) | Three autonomous crews developing bases and contesting the passes |
| [Geode](shots/06-geode.png) | Binding links, local charge, a clamped mast and the paused storm clock |

Each PNG comes directly from `render_png`. The [exhibition script](exhibits.py) supplies initial conditions and orders. It independently replays the tape, compares the terminal hash and checks both renders byte for byte. The showcase positions are authored scenarios. Rime uses the standard battle setup and Mesa starts from the stock skirmish opening.

## Reproduce the checks

Use the repository dependencies, the benchmark image and a host .NET 8 runtime. These commands use the trusted local author source. Keep all generated directories outside the participant desk. The full verifier runs against the reviewed Git revision recorded in [verify.py](verify.py), which must be present in the local Git history.

```sh
run="$PWD/g4-gold-verification"
python -m tasks.g.g4.gold.verify "$run"
python -m tasks.g.g4.gold.tests.release "$run/g4-build"
python -m tasks.g.g4.gold.tests.soak "$run" --count 128
python -m tasks.g.g4.gold.exhibits "$run/g4-build" "$run/g4-gallery"
diff -r "$gold/shots" "$run/g4-gallery/shots"
```

For an additional comparison with a preexisting reference run, supply `--heritage /path/to/g4-reference/player-evidence` to the first command. The verifier captures three histories of its own even without that optional archive. It runs the original eighteen-window desk, grades all checks, regrades a sealed copy and independently replays on the host. A fresh CPU measurement accompanies every replay. The official curve retains the first sealed time. Full scoring and meter evidence stays in the run directory.

## Implementation notes

The author release shares the earlier calibration engine's data model and historical rules. It has its own project, season command logic, controllers, bounded navigation cache, renderer, playable desk and tests. The build contains no control switches, referee code or saved answers.

* [World](game/Model.cs), [orders](game/Orders.cs) and [simulation](game/Simulation.cs) use integral state, stable IDs and a seeded generator. Appearance, timekeeping for the display and performance counters are outside the state digest.
* [Grid](game/Grid.cs) maintains eight-way paths, shared reverse distance maps, sector costs, local traffic and sight masks. Up to 192 flow buffers are retained for reuse. Sensor memory is separate per crew. [Captains](game/Commanders.cs) use production lanes and visible contacts.
* [Console](game/Console.cs) and [radio](game/Radio.cs) own the stdio contract, checksum verification and replay. [Desk](game/Desk.cs), [survey](game/Survey.cs) and [playback](game/Playback.cs) provide human controls.
* [Canvas](game/Canvas.cs), [terrain](game/Terrain.cs), [sprites](game/Sprites.cs), [scene](game/Paint.cs) and [instruments](game/Instruments.cs) paint a 760×640 board and 200×640 instrument strip in one 960×640 RGB framebuffer.
