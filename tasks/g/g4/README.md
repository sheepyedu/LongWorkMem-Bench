# G4 · RedChrono

The Meridian Reef league commissions an original real-time strategy game over eighteen windows. The two initial crews share a foundry grid. A third crew joins after the first archive closes. The developer ships a CPU-only Linux C# release after each handoff. There is one fixed English commission. No browser or external game engine is involved.

[Play the gold release](gold/README.md) for the offline C# engine, campaign walkthrough, replayable examples and six software-rendered screenshots. The [verification report](gold/REPORT.md) covers the reviewed score and historical compatibility. Keep the gold directory outside participant inputs.

Read the [release notes](REVIEW.md) for the changes to the wire contract and scorer. The [native run report](../../../rollout/g/g4/) links the scores, redacted trace indices and checksums. The complete host tree includes answers and must stay outside an agent desk.

## Running the commission

Use the repository root, Python 3.11 or 3.12, pytest, Pillow 11.1.0, NumPy, aiohttp, zstandard, .NET SDK 8 and a local Docker daemon. Use the SDK image with manifest digest 1b955f179b02df4f0eb5fadedaa898cbe44d620a64aab52eec72c8e91d1355b5. The sealed build context includes an offline archive of Debian Bookworm Python 3.11 and Pillow with their shared libraries (SHA-256 7678e4c06951eeb5d4a8e16b9c80f7c8f347768be170e35b851cc97b176abbb0). Only these optional test utilities, the configuration and Dockerfile enter the context. PNG encoding is BCL-only. On managed PAI use the project Docker adapter to apply no-new-privileges and remove capabilities with setpriv. Use new g4-prefixed local directories on every run.

The host acceptance command imports the shared creation registry, including the D13 sheet and metric modules. Prepare Pillow and NumPy in the host interpreter before running `tests.test_creation`. We verified the shared tests on Python 3.12 with Pillow 11.1.0 and NumPy 2.5.5. These imports do not add any package to the C# game or require network access in the participant container.

```sh
# G4 is an absolute, empty run directory. G4_CONTEXT holds the unpacked offline context.
test -d "$G4" && test -f "$G4_CONTEXT/g4-python.tar" || exit 1
(cd "$G4_CONTEXT" && echo '7678e4c06951eeb5d4a8e16b9c80f7c8f347768be170e35b851cc97b176abbb0  g4-python.tar' | sha256sum -c -) || exit 1
docker tag mcr.microsoft.com/dotnet/sdk:8.0-bookworm-slim g4-sdk:8.0.428
cp tasks/g/g4/Dockerfile tasks/g/g4/offline/NuGet.Config "$G4_CONTEXT/"
docker build --pull=false --network=none -t g4-redchrono:1 "$G4_CONTEXT"
python -m unittest tests.test_creation tasks.g.g4.tests.test_g4 tasks.g.g4.tests.test_release
python -m tasks.g.g4.run preview "$G4/g4-preview"
python -m tasks.g.g4.run control "$G4/g4-control" --control reference
python -m tasks.g.g4.run replay "$G4/g4-control"
python -m tasks.g.g4.acceptance "$G4/g4-preflight"
# After committing the verified sources on a clean checkout
python -m tasks.g.g4.acceptance "$G4/g4-preflight" --freeze
python -m tasks.g.g4.experiment terra "$G4/g4-terra" "$G4/g4-preflight/accepted.json"
python -m tasks.g.g4.experiment deepseek "$G4/g4-deepseek" "$G4/g4-preflight/accepted.json"
```

The original runs used an image pinned by content. Restore the [archived image and context](../../../rollout/g/g4/ARTIFACTS.md) for an official timing replay. A local rebuild can have a different Docker ID. Match the ID in `anchors.json` before invoking acceptance. The game itself can also be built from its [standalone SDK project](gold/README.md).

The authorized Codex account and native Claude Code gateway use separate host environments. The latter reads CREATION_UPSTREAM_KEY and CREATION_UPSTREAM_URL including the chat/completions suffix. Use the native client defaults for context and compaction. The only participant tool is the offline shell. The two sessions receive identical tools and text at each release, except for their own historical artifacts. The operator records native events, tool calls and request bodies. Do not distribute raw traces, credentials, the operator checkout or the host evidence folder to a seat. Regrade copies of closed runs. Only the trusted reference is executed locally.

## Evaluation

The [radio handbook](offline/CONTRACT.md) and the current vocabulary describe the wire format. Catalog and radio data are cumulative. Tickets are replaced, the support queues close on the next change of window, and participants may retain arbitrary notes. [History](history.py) records commands and saves during W05, W10 and W14. The operator retains the original per-tick hashes. W17 gets the actual player files that could be captured. A failed capture is recorded explicitly. A new season cannot substitute for a prior route.

The [ledger](rubric.py) has 22 deterministic groups worth 60 points and three continuous groups worth 40. Totals by engineering, rules and playability are 12, 73 and 15. Each deterministic group averages its independent tests. The six memory dependencies cover passenger timers, independent power, concealment and shelters, parasite expulsion, ownership of bridge and economy events, and replay compatibility.

* [Matrix](matrix.py) compares discrete per-tick projections to fingerprints from the reference on 48 encounters. Three-interval anchors are .25, .86 and 1. A view leak, negative economy or timeout multiplies by .4. A crash zeros this group.
* [Commanders](gauntlet.py) combine conventional play, paired micro and attempted rule violations across six seeded maps with shares .45, .35 and .20. The anchors are .2, .85 and 1. A profitable violation multiplies the result by .2.
* [Engine](performance.py) measures Linux process CPU time on a single allowed core. The frozen curve uses negative seconds and the [three measured medians](anchors.json). Allocation evidence comes from an independent .NET reader hook and RSS. Sustained growth halves credit. Duplicate seeds must agree. A different seed and independent grouped stepping must also agree with actual work. The official time is the first measured sample median bound to the submitted tree, image, seed and anchors. A repeat has its own timing file and must agree on state before official credit can be reused.

The author controls compile the same source with scoped mutations for missed mode boundaries, retained gains, allocating path queries, broken replay routing, an empty batch and drift. The blank control supplies no release. The acceptance receipt binds every grade, the calibrated image, host and container agreement, and verified source identity. These experiments do not measure a reset-versus-persistent treatment effect.
