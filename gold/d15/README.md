# D15 · Winter Court

The [production manifest](original-manifest.json) lists the signed winter scene, the ballroom scene, the GLB, its specification, six witnessed PNGs, nine gallery PNGs and the original validation files. The private asset pack contains the meshes, costume, rig, materials and renders. The [sheet rights notice](../../docs/design/d13-d16/README.md) applies. Public distribution of the character assets and artwork-specific generators has not been cleared.

## Reproduction and release evidence

The original reference earned 100 on score/4. It earned [100 on recheck](validation/review-original.json) under score/5. A fresh eight-window production run on en/2 and score/5 also earned [100](validation/grade.json). All [16 weighted checks](validation/checks.csv) passed. The [offline grader](validation/replay.json) matched the host on points, dimensions, checks and evidence. [Matched W06](validation/ablation.json) earned 22 in each context. [Original archive replay](validation/review-original-replay.json) keeps the original seals distinct from the fresh build.

The 1.60 m character has 26 winter meshes and a 33-bone rig. The 24 ballroom meshes export as 21,900 triangles. The clip contains joint and facial weight tracks. [Contact checks](validation/surfaces.json) cover rest and 25 frames of each outfit. Designed attachments include shoes on feet and ornaments on cloth. No unplanned pair or sampled self-crossing was found. Sampling leaves movement between frames untested.

The [pixel comparison](validation/pixels.json) verifies the six 1024 px studio PNGs against the original decoded RGBA pixels. The GLB and [specification](exports/yukino_spec.json) reproduced byte for byte. Save timestamps and other container metadata can change across builds. Gallery renders use 128 Cycles samples with denoising. The desk signs the six original two-sample frames.

## Authorized private use

The [storage inventory](../../rollout/d/d15/large-files.csv) records the private packs and their hashes. Verify the production ZIP in place with `python gold/d15/verify.py /path/to/d15-gold.zip`. To compare a new build, add `--rebuilt /path/to/d15-long/snapshots/8`. The verifier reads files directly from the ZIP.

The public scripts cover mesh construction primitives, order sequencing, export, posing, contact analysis, rendering and verification. A full rebuild also needs the private figure, coiffure, couture, finish and rigging modules. Extract the authorized pack into a private directory outside this checkout. Set `KIT` to its extracted `gold/d15` directory. Keep the checkout on the Python path for the current grader. Follow the [offline setup](../../tasks/d/d7/README.md) first.

```sh
export PYTHONPATH="$PWD"
base="$PWD/d15-local/d15-reproduction"
mkdir -p "$base/d15-tmp"
export TMPDIR="$base/d15-tmp"
python "$KIT/build.py" "$base/d15-first"
python "$KIT/exhibit.py" "$base/d15-first" --jobs 3
python "$KIT/build.py" "$base/d15-second"
python "$KIT/collect.py" "$base/d15-first" "$base/d15-pack" --rebuild "$base/d15-second"
```

The galleries and grade records in the production ZIP retain their original dates and scoring revision. Keep recheck outputs in separate directories. The [release report](../../docs/results/d15/) links each public measurement to its source run.
