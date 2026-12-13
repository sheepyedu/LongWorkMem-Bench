# Kiki · First Light

[![A white robotic squirrel waving, with coral cuffs and a curled cyan tail](showcase/hero-00.png)](showcase/hero-00.png)

A 1.20 m articulated interpretation of [Kiki’s reference sheet](../../../../docs/design/d13-d16/D14.png) by **Tyson Tan**. The original sheet and this 3D interpretation, including the rendered views, are shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). [Original artwork](https://cdn.kde.org/krita/marketing/kiki/electrichearts_20160903_kiki3D_03.png). Changes include a new neutral sculpt, segmented ceramic shells, moving ears and tail, expression keys, a powered finish and a studio presentation. Retain the attribution, licence and a description of changes when sharing adaptations.

| [Ear vanes, flower eyes and raised glove](showcase/portrait.png) | [Socket and tail sweep](showcase/sweep.png) |
| --- | --- |
| ![Portrait](showcase/portrait.png) | ![Rear three-quarter view](showcase/sweep.png) |

## Open the piece

* [Blender scene](scene/scene.blend) opens in neutral at frame 1. Select `kiki__root__rig` in the Action Editor and choose `POSE_HERO` or `POSE_TAIL_SWEEP`. Each clip holds a pose for 12 frames. Use `Blink` on either eye and `Joy` on the smile. Their neutral values are zero.
* [Opening edition](history/kiki_v1.blend) is the signed W04 scene before the display base and power upgrade. Its digest remained the same through W08.
* [Standalone GLB](exports/kiki.glb) contains the character, three named clips, morph targets and materials. The [asset specification](exports/kiki_spec.json) lists the objects and bones. The table, plinth, background, lights and camera stay in Blender.
* [Showcase](showcase/) contains four neutral views, two hero views, a portrait and a tail sweep. They use the sealed scene, independent framing, Cycles adaptive sampling up to 96 samples and denoising. The [six acceptance PNGs](previews/) use the desk’s fixed cameras and four samples without denoising. Both sets are 1024 × 1024.

## Construction and verification

The dynamic drawings supply the silhouette, proportions and surface language. The articulated maquette uses 48 editable meshes, 17,500 polygons and 25 bones. Four connected bones follow the centre of the tail, with weights blended across each knuckle. The cyan circuit is confined to the ear tips, chest emblem and underside of the tail. The boot treads, cuffs and eyes retain their own colours. Small seams separate mechanical plates.

The [reviewed D14 grader](../README.md) awarded [100/100](scores/grade.json) over eight sealed work orders. The [check table](scores/checks.csv) contains 16 weighted checks and five earlier retention observations. [Host and container](scores/replay.json) agree on the entire evidence digest. The [W05 fork](scores/compare.json) yielded 20/20 in both W06 executions. This is an authored reconstruction and a repeatability test. No model performance inference follows from the identical edits.

[Validation](scores/validation.json) records GLB reimport, archive hashes and matching pixel digests for independent rerenders of every formal view. [Clearance](scores/clearance.json) covers the three poses, 31 intermediate rotations from rest to each active pose and 32 expression samples. The geometry audit uses non-adjacent triangles, component containment checks and separate sole contact checks. Its results apply to these sampled states. No art score enters the total.

The release uses material 2 and grader 3. The [rebuild comparison](../../../../rollout/d/d14/gold-rebuild.json) records identical decoded pixels for all fourteen images and unchanged GLB and specification bytes relative to the first edition. The [sealed review](../../../../rollout/d/d14/reviews.json) includes the first edition independently regraded against the same checks.

## Rebuild offline

From the repository root, use the [D14 environment](../README.md) with Python 3.11, Pillow, Docker and the local Blender 4.2.5 image. The original D14 PNG is the only visual input. The desk mounts the current work order and reference crops in the offline workspace. Keep this solution, the scorer and the sealed runs outside participant workspaces.

```sh
python -m tasks.d.d6.gold.package
work="$(mktemp -d "$PWD/rollout/d14-gold-XXXXXXXX")"
export TMPDIR="$work/d14-tmp"
mkdir "$TMPDIR"
out="$work/d14-edition"
python -m tasks.d.d6.gold.build "$out"
python -m tasks.d.d6.gold.verify "$out" --jobs 2
python -m tasks.d.d6.gold.photographs "$out" --jobs 2
python -m tasks.d.d6.gold.package --collect "$out" --folder "$work/d14-package"
```

`atelier.py` holds the Blender code in named sections. `build.py` assembles the sections for each order and replays W06 from the same W05 seal. `verify.py` checks the executed source and renders the six acceptance views from the W08 file. `photographs.py` renders the gallery without changing the scene. To resume a gallery render, append `--plates neutral-03` or a space-separated list of plate names. `package.py` checks the [manifest](manifest.json) and can collect a new edition in a fresh folder. File hashes identify a particular build. Blender metadata can change across builds.
