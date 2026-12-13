# RuleShift · Night Garden

Momo is a little owl with a sprout on its head. Move the words around its garden and the world changes. A loose **WIN** can turn a flag into a goal. A stone dropped down a well can leave a key behind. One word out of place can leave you with nobody to move.

![Momo in the first room with four active rules beside the board](shots/01-first-light.png)

[Verification report](REPORT.md) · [Scores by window](proof/checks.csv) · [Seven-room recording](examples/playthrough.json) · [Saved position](examples/foundry-turn-06.json) · [Solutions](examples/routes.json)

## Play

The gold project lives in [game](game/). It uses the .NET 8 SDK, SDL2, SDL2_ttf and DejaVu Sans on Linux. The game draws the tiles, sprites, landscape, palette and interface into a native software window. No art downloads or package feeds are needed.

Run from the repository root on a desktop with those dependencies installed.

```sh
gold="$PWD/tasks/g/g2/gold"
dotnet run --project "$gold/game" -c Release
dotnet run --project "$gold/game" -c Release -- --watch="$gold/examples/playthrough.json"
dotnet run --project "$gold/game" -c Release -- --save="$gold/examples/foundry-turn-06.json"
```

The normal launch opens **First Light**. Tap Right five times, Up and Right to finish the first room. The gold flag works because `BANNER IS WIN` is intact. In the second room, find out what happens if the last word is missing.

| Input | In the garden |
| --- | --- |
| Arrows or WASD | Move every YOU once. Holding a key does not advance the game. |
| Space | Wait for a turn. Moving objects still act. |
| Z or R | Undo one turn, including a loss, or reset the room. |
| 1–7 or numbered buttons | Open a room. Choose Classic or Season before starting a lesson or lab. The two challenges open in Season. |
| Enter | Continue after a win or play the current editor draft. |
| E | Open the editor, return to the draft after a playtest or return to the suspended game. |
| F5 or F9 | Replace the local save or load it. The save carries its edition and undo history. |
| Pointer | Hover over a rule to see its source cells. Hover over a stack to read its occupants. |

A blocked direction still counts as a turn. A move uses the rules at the start of that turn. Watch the live rule list change when a word moves. A blue underline indicates a floating piece. The small arrow on an autonomous piece shows its current facing. When no YOU remains, undo or restart to recover.

## Explore the rooms

| Room | A detail to watch | Native capture |
| --- | --- | --- |
| 01 First Light | Push both stones together without closing off the path. | [Opening](shots/01-first-light.png) |
| 02 Loose Letters | Complete a vertical sentence by pushing a word sideways. | [A new rule](shots/02-loose-letters.png) |
| 03 Turn the Key | Place the key on the correct side of the lock. | [Win and advance](shots/07-turn-the-key.png) |
| 04 The Deep Well | A condition checked at the instant of removal changes what is left. | [Replay, move five](shots/09-deep-well.png) |
| 05 Clockwork Lock | A moving key reverses while you travel through linked pools. | [Small window](shots/06-clockwork-lock.png) |
| 06 Ember Foundry | Turn a stone into a key, change the direction of the push and restore the goal. | [After the fire](shots/03-ember-foundry.png) |
| 07 The Sky Ferry | Change elevation, cross a hazard and find a second landing after teleporting. | [Three occupants and a traced rule](shots/04-sky-ferry.png) |

![The Sky Ferry with the source cells of a conditional rule highlighted](shots/04-sky-ferry.png)

## Make a room

Open [Editor](shots/05-workshop.png) and select an object or a word. Each click adds one piece, so you can paint a stack. **Erase** removes the top entry one at a time. **Turn** rotates the most recently placed resident. **Terrain** switches an empty cell between water framing and a path. **New** starts with an empty floor. Z and Y undo and redo edits. Pick **Play draft** to try the position, then **Back to edit** to recover the unplayed draft.

**Export** copies the room JSON. To replace it, click the level field, press Ctrl+A, paste with Ctrl+V and click **Import**. The editor preserves the last valid draft on an import error. Export the draft before leaving the editor. The seven source rooms stay unchanged on disk.

## Watch or continue

Open the [save and replay panel](shots/08-replay-desk.png) with **Import**. Paste a saved position and choose **Load save**, or paste a recording and choose **Play recording** to run all inputs through to the final position. **Watch step by step** opens the animated viewer. Use Space to pause, Left and Right to move one input, Up and Down to switch rooms, and Enter to take control. The speed button cycles through half, normal, double and quadruple speed. Stepping backwards rebuilds the preceding input prefix, including any recorded restart or undo.

**Copy recording** exports the path to your current position. **Copy save** also includes the current pieces, allocator and undo stack. Earlier version 1 saves without an input journal remain playable. Start a fresh room to record a full route from one of those saves. Mute, personal move records and the single quick slot live under `$XDG_DATA_HOME/ruleshift` or the platform local application data directory.

![The paused recording in the fourth room](shots/09-deep-well.png)

## Reproduce the release

Preload the [G2 images](../README.md#native-toolchain) once. The build below runs with the network disabled and does not write to the project. Supply a fresh directory outside the checkout.

```sh
gold="$PWD/tasks/g/g2/gold"
root="$(mktemp -d /var/tmp/g2-night-garden.XXXXXXXX)"
export PYTHONPATH="$PWD"
"$gold/build.sh" "$root/release"
(cd "$root/release" && sha256sum -c SHA256SUMS)
"$root/release/dist/RuleShift" --level=lab-2 --width 820 --height 640
```

The Linux x64 executable is framework-dependent. With no desktop on the host, run the following check inside the player image. It opens the actual Release application with SDL's dummy video driver, watches every recorded win, continues the save, then checks repeated replay batches. The gallery and official UI tests use X11.

```sh
docker run --rm --pull=never --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --tmpfs /tmp:rw,exec,nosuid,size=256m \
  --env HOME=/tmp --env XDG_DATA_HOME=/tmp/g2 \
  --volume "$root/release/dist:/app:ro" --volume "$gold/examples:/gold/examples:ro" \
  --volume "$gold/smoke.py:/gold/smoke.py:ro" --entrypoint /usr/bin/python3 \
  lwm-g2-native-player:1 /gold/smoke.py /app/RuleShift
```

For the native tests and scoring, install the host dependencies from the [G2 task](../README.md#acceptance-and-runtime). Each scoring directory must be new. The campaign submits this same finished project at all ten windows. See the report for how to interpret the result.

```sh
python -m unittest -v tests.test_creation tasks.g.g2.tests.test_ruleshift tasks.g.g2.gold.tests.test_game
python "$gold/verify.py" "$root/campaign"
python "$gold/offline.py" "$root/campaign" "$root/replay"
python "$gold/capture.py" "$root/shots"
python -m tasks.g.g2.acceptance "$root/controls" --jobs 2
python "$gold/crossplay.py" "$root/controls/reference"
```

For a separate timing diagnostic on busy hosts, run `python "$gold/calibrate.py" "$root/paced" --jobs 4`. This spaces key and pointer operations by at least 60 ms for the controls only. The official product run above uses the default event timing.

`witness.py` regenerates the three example files from independently searched paths after checking every state hash against the native build. `capture.py` sends physical key and pointer events through the benchmark display and writes its unedited PNG bytes. Neither helper is part of the game. The [engine](game/Engine.cs) and [parser](game/RuleParser.cs) extend G2's C# reference, and [Desktop.cs](game/Desktop.cs) extends its SDL kit. The artwork, interface, viewer and seven rooms were authored for Night Garden.
