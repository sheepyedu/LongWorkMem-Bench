# G5 · CinderCrypt Gold

The sea has lowered around five observatories. Relight the lamps, collect three guardian keys, and enter the Sunless Court. The four [completed journeys](journeys/g5-routes.json) start at Mooring with an empty pack. The Templar invests in Orbit, the Arcanist casts Sleet, the Ossuary raises allies, and the Strider opens with Bore.

![The Copper Drift encounter rendered by the Gold binary](screenshots/g5-02-copper-storm.png)

## Run the game

Work from the repository root on x86-64 Linux. The existing [G5 build](../build.sh) provides the Docker image `g5-cindercrypt:1` with Rust 1.85.1 and 21 locked vendored crates. On this workstation the image is already installed. On an air-gapped workstation restore the approved image archive with `zstd -dc g5-offline-images.tar.zst | docker image load` first. The local build never pulls an image. Docker needs write access to the selected output directory.

```sh
export PYTHONPATH="$PWD"
export D="$PWD/tasks/g/g5/gold"
export R="$PWD/runs/g5-gold-local"
mkdir -p "$R/g5-tmp" "$R/g5-play"
export TMPDIR="$R/g5-tmp"
"$D/build.sh" "$R" test
(cd "$R/g5-play" && ../dist/cindercrypt --play --class Arcanist --seed 73 --fog)
"$R/dist/cindercrypt" --preview --class Templar --act 3 --ticks 50 --out "$R/g5-preview.png"
```

The only runtime file is `dist/cindercrypt`. The working directory stores saves, PNGs and the Hardcore retirement journal. Use a writable directory and keep the journal beside the saves. The retirement guarantee covers the protocol and restarts in that directory. It assumes an intact local filesystem.

Choose `--class Templar|Arcanist|Ossuary|Strider`, `--mode Standard|Ladder|Hardcore|Rush`, `--difficulty Normal|Nightmare|Hell`, `--players 1..8`, `--seed` and a short unique `--id`. The default client needs a Linux terminal of at least 80 columns and 24 rows. `--pixels` samples the live framebuffer into true-colour half blocks. A large local terminal works best. Press P to save the full 960 × 640 frame. The game uses a 40 ms fixed step even when the display is slower. A pause or open command line stops the clock.

| Key | Action |
| --- | --- |
| WASD, R | Move, toggle run. Running drops defense to zero and divides block by three. |
| X, E, C | Fire at the nearest target, strike at close range, toggle automatic shots. |
| 1–9, T then 1–9 | Cast the listed skill or invest a rank. Earn a rank for each 50 XP. Blink aims five cells along the last heading. |
| H, J, G, Z | Drink life or mana, collect the oldest free drop, switch hands. |
| B, N, U | Hire a maul companion or revive a fallen hire, advance from a cleared room, spend three keys to enter the Court. |
| F, V, P | Toggle exploration fog, switch views, write a full-size PNG. |
| K, L, Space, Q | Save, load, pause or resume, quit. |
| `:` then Enter | Open a town command line. Escape cancels the command. |

Try `:hire pike`, `:order shield 2 0`, `:list`, then `:equip f5 guard` using the actual item id. Coordinates are zero based. More examples are `:inspect t9`, `:list 2`, `:stash t9`, `:unequip f5 1 0`, `:refit t9 helm`, `:charm tablet 9 0`, `:gamble 6 0`, `:cube f5 drill`, `:socket f5 1`, `:sell t9`, `:repair f5`, `:refill` and `:difficulty Nightmare`. Town commands use the same atomic action path as the wire interface. The catalogue's rune ranks are directly selectable. At the forge each rank fills one socket in order. Only Ladder can newly activate the six seasonal words.

## Game and wire format

The Gold source extends the author's existing G5 simulation. It has no calibration switches or scorer input. [The console specification](../offline/CONTRACT.md) and [field catalogue](src/atlas.json) define the released mechanics. To query the engine, issue UTF-8 JSON-RPC lines to `dist/cindercrypt --eval-stdio`.

```sh
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"init","params":{"seed":41}}' \
  '{"jsonrpc":"2.0","id":2,"method":"create_char","params":{"class":"Ossuary","zone":9}}' \
  '{"jsonrpc":"2.0","id":3,"method":"issue_actions","params":{"actions":[{"op":"cast","skill":"raise"}]}}' \
  '{"jsonrpc":"2.0","id":4,"method":"step_ticks","params":{"ticks":25}}' \
  '{"jsonrpc":"2.0","id":5,"method":"get_state","params":{}}' | "$R/dist/cindercrypt" --eval-stdio
```

| Area | Implementation |
| --- | --- |
| [State and persistence](src/main.rs) | Checked request batches, per-character death journal, ordered inputs, v05, v10 and v14 adapters. Legacy state projection and FNV-1a match the field console. |
| [Combat](src/battle.rs) | 36 skills, four timing channels, resource and hit resolution, typed resistances, raw immunity classification, synergy ranks and class interactions. |
| [Campaign](src/world.rs) | 20 rooms, 32 species, 14 elite traits, five guardians, three Court bosses, summons and three hirelings. The final regular room runs five waves. |
| [Equipment](src/gear.rs) | 10 × 4 grid, compacting belt, 64 affixes, 24 uniques, four sets, 20 rune ranks, 16 words and 12 recipes. Derived stats invalidate on loadout, skill and hire changes. |
| [Simulation](src/space.rs) | Dense component lists, stable ids and a 240-cell bitset spatial index. Effects reuse their buffers. The impact log is bounded at 192 records. The ground queue keeps up to 1024 finds and retires the oldest at capacity. |
| [Tide lab](src/stress.rs) | The specified synthetic torus uses contiguous position and velocity columns and a 32 × 32 contact grid. Every frame integrates 740 objects and resolves all 240 actors in order. The unit test compares to a pairwise implementation. |
| [Visuals](src/render/mod.rs) and [client](src/play.rs) | Original CPU sprites, positional spells, terrain lighting, bitmap type, exploration mask, status icons and equipment. The renderer reads state and never advances the simulation. |

Gold adds optional `fog` on `render_png` and the commands `train`, `order`, `refit` and `refill` to the field protocol. A refit costs 35 gold and changes the base of an unsocketed bag item. An order costs 55 for ordinary bases and 70–210 for charms. A refill costs five per missing flask. The normal drop generator keeps the original draw order, ranks and item bases. These additions leave old tapes usable.

## Reproduction and evidence

Use the Python environment listed in the [G5 workstation guide](../README.md). The author tools expect the repository root on `PYTHONPATH` and trusted binaries compiled from this directory. The scoring sandbox receives only the Rust project and its executable. All checks below use a fresh `R` from the build example. Verification creates a new destination and refuses to overwrite sealed results.

```sh
python "$D/tools/journey.py" "$R" --out "$R/g5-journeys"
python "$D/tools/gallery.py" "$R" --routes "$R/g5-journeys" --out "$R/g5-gallery"
diff -r "$D/journeys" "$R/g5-journeys"
diff -r "$D/screenshots" "$R/g5-gallery"
python "$D/tests/replay.py" "$R"
python "$D/tools/verify.py" "$R"
python "$D/tools/timings.py" "$R"
python -m unittest -v tests.test_creation tasks.g.g5.tests.test_engine tasks.g.g5.tests.test_review
```

For the historical cross-check, pass the earlier sealed author reference run to `python "$D/tests/soak.py" "$R" --legacy "$LEGACY"`. If that archive is unavailable, create an independent baseline with `python -m tasks.g.g5.run control "$R/g5-legacy" --control reference` and set `LEGACY="$R/g5-legacy"`. This extra test also exercises a real pseudo-terminal, malformed requests, retirement across process restarts and a long series of independent stress calls.

- [Final acceptance and 25 checks](report/final/) · [Earlier score/7 evidence](report/README.md)
- [Player incidents and release notes](report/incidents.md)
- [Gallery manifest with frame hashes and PNG checksums](screenshots/g5-frames.json)
- [Templar](journeys/g5-templar.json), [Arcanist](journeys/g5-arcanist.json), [Ossuary](journeys/g5-ossuary.json) and [Strider](journeys/g5-strider.json) action tapes

The first five frames show prepared loadouts in live encounters, and the sixth adds hostile training actors. The last two replay the recorded campaigns from fresh characters. All eight files are unedited PNGs returned by the static engine.
