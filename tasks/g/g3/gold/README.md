# ThunderWing Gold

See the [release 3 retest](../../../../rollout/g/g3/) for the latest rebuild, route sweep, individual scores and sealed replays.

Playable author edition for the single G3 commission. See the [verification report](REPORT.md), [flight console](../offline/CONTRACT.md), [schema](../offline/protocol.json) and [frame manifest](screenshots/frames.json). Keep this directory on the operator side of the desk.

![Ready room](screenshots/01-ready-room.png)
![Cinder Belt](screenshots/05-cinder-spiral.png)

## Fly

Run the following from the repository root on Linux with Python 3.11, the [G3 prerequisites](../README.md) and the preloaded G3 image. The build stages all fifty charts outside the checkout and embeds them into the assembly. The apphost uses the .NET 8 runtime. The build uses no package feeds.

```sh
export G3_GOLD_BUILD="$(mktemp -d /var/tmp/g3-gold-XXXXXXXX)"
python -m tasks.g.g3.gold.build "$G3_GOLD_BUILD"
"$G3_GOLD_BUILD/dist/ThunderWing" --play
```

The window requires a local display and system libSDL2-2.0.so.0 for keyboard input and a CPU surface copy. The engine, frame composition and PNG encoder are C#. On a headless Linux desk use the built-in true-color terminal view. Use a large terminal. At smaller sizes the terminal samples fewer pixels and short key holds approximate continuous movement. The headless modes and terminal view have no SDL dependency.

```sh
docker run --rm -it --pull=never --network=none --read-only --tmpfs /tmp \
  --name "g3-gold-play-$$" -v "$G3_GOLD_BUILD/dist:/app:ro" -w /app \
  g3-thunderwing:1 ./ThunderWing --play --tty
```

In the ready room use **1–4** to cycle the ship in each slot, **F** for solo or convoy, **M** for campaign or endless, **C** for Classic or Season, **S** for stage, **A/D** for district, **R** for route, **T** for threat and **H/J/K** for armor, support and escort. Press **Enter** to launch. Each campaign stage is a fresh sortie. The next stage opens after a win. Marathon play carries the squad across waves.

| In flight | Action |
|---|---|
| Arrows, Z | Fly, hold Focus to slow down and show the 3 px core |
| Q / E | Previous / next available ship. The departing ship cools on the bench |
| Space | Hold up to 30 ticks, release for a ranked salvo. The primary fires automatically otherwise |
| X | Spend one bomb on a rising edge |
| V / B | Relay with the preceding slot for 12 sync, or spend 8 reserve to vent heat |
| R / F | Choose Red or Blue at mastery 3 |
| Z + R / Z + F | Choose Storm or Harbor at team level 4 |
| Tab | Pause and inspect the academy, then resume before making choices |
| Escape | Retire to the hangar or leave the application |

Nova opens a fan. Pierce passes through targets. Kite banks off the side. Frost freezes movement. Echo resets its contact list for the return trip. Spark arcs to a neighbor. Ember pays the original pilot for a delayed burn. Viper marks a target for another ship. Keep an eye on the heat of the next ship before spending a relay. A dashed line is safe to cross. An active sweep can reward only one graze.

## Reproduce

The following checks only launch the author edition. Choose new result directories. The official run creates all fifty progressive releases and loads the next chart from the actual ticket. It applies the complete Gold mechanics from the first release. The separate standalone build above installs the same charts in a single operation.

```sh
base="$(mktemp -d /var/tmp/g3-gold-check-XXXXXXXX)"
python -m unittest tests.test_creation tasks.g.g3.tests.test_engine tasks.g.g3.tests.test_fleet \
  tasks.g.g3.tests.test_generations tasks.g.g3.gold.test_gold
python -m tasks.g.g3.gold.replay "$G3_GOLD_BUILD" "$base/g3-replays.json"
python -m tasks.g.g3.gold.routes "$G3_GOLD_BUILD" "$base/g3-routes.json"
python -m tasks.g.g3.gold.gallery "$G3_GOLD_BUILD" "$base/g3-gallery"
python -m tasks.g.g3.gold.verify "$base/g3-cert"
```

The last command uses the ordinary creation desk, release 3 scoring and two independent reviews of sealed snapshots. The direct replay changes only where the trusted author's game process runs, following the existing acceptance procedure. Timed stress measurements always run in Docker. Fresh measurements remain available in the replay evidence. The original measured time stays attached to the submitted dist digest. Use the optional `--resume` flag only on an interrupted author build before grading. It verifies seals and the source files before finishing the outstanding deliveries.

## Design and evidence

* [Game.cs](game/Game.cs) and [Fleet.cs](game/Fleet.cs) extend the earlier author control. The Classic update order and serialized layout are preserved. The independent project has no control switches or grader imports. Season grants chart-independent scouts 12 + 2 × stage XP and awards cache pickups on credited elite kills. Its denser second phase uses interleaved spirals. All five threat modifiers apply to chart patrols.
* [Space.cs](game/Space.cs) uses a padded grid with 8 px cells. Each endpoint query checks four neighboring cells and visits each unordered pair once. Live escort ties retain the historical 4 px tile ordering. The flight pool recycles ordnance and spent-target lists. The main flight loop still allocates IDs and JSON replies.
* [Program.cs](game/Program.cs) and [Archive.cs](game/Archive.cs) implement the nine commands. Classic solo films without revision, port, threat or squad use the pre-convoy digest. Convoy films preserve their full schema. Serialized saves carry a typed SHA-256 checksum. The four [earlier records](records/) contain the original inputs, full hash sequence, independent physical witnesses and the original receipt digest. W03 also includes the historical mid-battle save for each edition.
* [Canvas.cs](game/Canvas.cs), [Sky.cs](game/Sky.cs), [Sprites.cs](game/Sprites.cs), [Battle.cs](game/Battle.cs) and [Instruments.cs](game/Instruments.cs) compose the 480 × 640 RGBA frame. The starfield, fog, planet, metalwork, type and lighting are procedural. Fog is confined to the background. [Hangar.cs](game/Hangar.cs) and [FlightDeck.cs](game/FlightDeck.cs) present the roster, academy and fixed-step controls. Presentation never consumes the flight RNG.
* The four [new films](films/) contain only settings and one input per tick. They were authored with a steering script and final key adjustments. None use stage overrides. Reproduce a particular frame with `"$G3_GOLD_BUILD/dist/ThunderWing" --film tasks/g/g3/gold/films/cinder.json --frames 625 --out "$base/g3-cinder.png"`. Add `--academy` for the pause view. Use `--hangar --out "$base/g3-hangar.png"` for the roster.

| Screenshot | Recording | Tick | Visible check |
|---|---|---:|---|
| [Ready room](screenshots/01-ready-room.png) | Hangar | 0 | Roster, controls and livery |
| [Azure Orbit](screenshots/02-azure-orbit.png) | Orbit | 244 | Sidecar position, mount under fire and shield ring |
| [Mist Docks](screenshots/03-mist-docks.png) | Docks | 120 | Swarm, mist and a fresh tag to Viper |
| [Spark tag](screenshots/04-spark-tag.png) | Marathon | 470 | Outgoing fan, Spark salvo and drive halo |
| [Cinder spiral](screenshots/05-cinder-spiral.png) | Cinder | 625 | Dense double spiral and Storm charge |
| [Warning](screenshots/06-warning.png) | Marathon | 840 | Harmless dashed path and locked phase |
| [Sweep](screenshots/07-sweep.png) | Docks | 696 | Solid sweep and Focus core |
| [Flight school](screenshots/08-flight-school.png) | Marathon | 1248 | Mastery, Blue licenses, Harbor doctrine |
| [Sixth wave](screenshots/09-sixth-wave.png) | Marathon | 1248 | Carried growth, reserve, active overdrive |
| [Stage clear](screenshots/10-stage-clear.png) | Cinder | 796 | Last-stage outcome after a left dodge |
