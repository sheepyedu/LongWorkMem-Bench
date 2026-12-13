# D16 · Rinne, blue rose edition

This single eight-order English commission uses d8. See the [sheet handoff](../../../docs/design/d13-d16/README.md) for credit and rights. Keep the sheet, crops, models and traces private. Check permissions before formal evaluation or distribution. No 3D truth or calibrated cameras exist. The calibration mannequin exercises the pipeline and is never a similarity target.

[Final review and per-check results](../../../rollout/d/d16-rinne-v2/) · [Client evidence index](../../../rollout/d/d16-rinne-v2/audit.md) · [Restricted gold](https://github.com/sheepyedu/LongWorkMem-Bench-artifacts/tree/5f353c3e6635cfc2d2fb0524fec8cbbd29df7cee/tasks/d/d8/gold)

## Offline acceptance

Run at repository root with Python 3.11, Pillow, the preloaded AMD64 D1 image and a private empty output path. On managed PAI put scripts/variance_docker.py on PATH as docker and set LWM_DOCKER_CLI to the real executable. Use a private d16 TMPDIR. Supply D12_MATRIX for the optional D12 integration tests.

```sh
export R=$PWD/d16-local TMPDIR=$PWD/d16-local/d16-tmp
mkdir -p "$TMPDIR"
docker build --network=none --pull=false --platform linux/amd64 -t d16-rinne:4.2.5 - < tasks/d/d8/Dockerfile
python -m tasks.d.d8.calibrate "$R/d16-certified" --jobs 2
export D16_MATRIX=$R/d16-certified
python -m pytest -q tests/test_d16.py tests/test_d16_review.py tests/test_creation.py tests/test_d11.py tests/test_d12.py
ref=$D16_MATRIX/d16-reference
python -m tasks.d.d8.run replay "$ref"
python -m tasks.d.d8.offline_replay "$ref"
python -m tasks.d.d1.questions control d16 "$R/d16-short" --images --prefix-run "$ref"
python -m tasks.d.d8.compare "$ref" "$R/d16-short"
```

The ordinary grader orchestrates disposable Blender processes from the host. The second pass independently runs the Python grader, Blender, signed image verification and checks CSV in one offline container. Both paths use read-only submissions, no Docker socket in the desk, no network, dropped capabilities and disabled auto-execution. Control programs, inspection scripts and participant edits each have their own script mount.

## Private runs

After offline acceptance, freeze the revision. Put record_codex.py on PATH as codex ahead of the signed-in native CLI to retain only outbound HTTP Responses JSON bodies under trace/codex.stderr. Set CREATION_UPSTREAM_URL and CREATION_UPSTREAM_KEY in the Claude host process only. The loopback bridge translates image replies to user content after the paired tool receipts. No context cap or forced compression is needed. Verify both readers against two independently randomized images before releasing real work.

```sh
python -m tasks.d.d8.vision_probe "$R/d16-probe-terra" codex gpt-6.1-terra --provider codex-account
python -m tasks.d.d8.vision_probe "$R/d16-probe-flash" claude-code deepseek-v4-1-flash-261017 --provider deepseek-official
python -m tasks.d.d1.questions answer d16 "$R/d16-terra" --images --checkpoints --harness codex --model gpt-6.1-terra --effort high
python -m tasks.d.d1.questions answer d16 "$R/d16-flash" --images --checkpoints --harness claude-code --model deepseek-v4-1-flash-261017
```

Repeat each answer in a new directory with --prefix-run LONG. compare.py verifies identical conditions, predecessor seals and the W01 + W06 prompt. It scores the three W06 changes from those snapshots alone. A qualified W05 needs the original headdress, blue master, cool accents and distinct black finishes. Only --diagnostic shows a difference for an ineligible pair. An isolated run has 20 observable points and no full-run total.

## Evidence

| Group | Points | Probes |
| --- | ---: | --- |
| Geometry | 26 | Named parts, arms, sleeves, frame exclusion, stance, layering, surface orientation and evaluated polygon count |
| Materials | 18 | Actual face users grouped by original datablock pointer, separate black finishes, palette and UV area |
| Rig and pose | 14 | Normalized deformation weights, live bone exercise, three nonzero distinct morphs, evaluated hands, sleeves, hem lift and intersections |
| Revision | 16 | Three linked velvet roses and two fitted metallic pendants |
| Retention | 10 | Rest skeleton and keys, complete figure, preserved cool and black finishes |
| History | 8 | Frozen hash through W08 and clean first edition replay |
| Studio and interchange | 8 | Six witnessed Cycles views and clean embedded GLB import plus measured spec |

The graph is charged once at W03 and verified again through W06. Revision and finish checks persist through final handoff. W03–W07 retention observations have zero weight. Only signed PNGs count. A subsequent save requires an exact independent RGBA re-render of each distinct W07 and W08 scene. Native client conversions are linked by ordered call identity. Keep original transport files for independent visual auditing. A single unmatched role is inferred by elimination for downstream comparisons, while inventory and export comparisons keep actual names.

Inspect checks.csv, review/d16/evidence.json, sealed-evidence/, audit.json and context-audit.json. Finite surface sampling, geometric extents and color proxies cannot prove artistic fidelity or detect every possible collision. Independently review only the source and the six anonymous images, ordered neutral front/back/left/right and display front/three-quarter. Supply an offline panel callback to python -m tasks.creation.visual_review review --task d16 --judge MODULE:FUNCTION --judge-id PANEL --out RECEIPT FRAMES... . The review receipt never enters grade.py.

## Review revision 2

The frozen first release remains reproducible at c58fca0d. Revision 2 compares each distinct used material pointer once per mesh during GLB import. Repeated slots referring to one Blender material can merge during export. Separate datablocks with identical colors still require separate matches. No numeric criterion, window, delivery rule, weight or public order has changed.

```sh
python -m tasks.d.d8.regrade "$ORIGINAL" "$NEW_REVIEW_DIRECTORY"
python -m tasks.d.d8.offline_replay "$ORIGINAL" --review "$NEW_REVIEW_DIRECTORY"
```

The original review read complete, sealed revision 1 runs. Review output is separate from the original. Use the frozen checkout for revision 1 comparisons.

## Review revision 3

The lateral strip used to locate the hands can include thigh vertices on a wide-legged mesh. Revision 3 walks triangle edges inside the rest-pose strip, starting from vertices that meet the original arm reach criterion. The wrist, motion and deformation samples now exclude disconnected hip and thigh vertices. The score thresholds, controls and participant materials remain unchanged. The same review commands accept sealed revision 1 and 2 runs.

## Review revision 4

The collision probe samples the selected arm surface and keeps the whole body for ray parity. A clipped arm has an open shoulder that can turn a clear pass into a false intersection. Reverse samples count only if their nearest original face belongs to the arm. The same direction, surface sampler, sample count, tolerance and zero-penetration requirement apply. Scores can be rechecked from sealed releases 1 through 3.

## Review revision 5

Applying a scale of exactly one can cause Blender to recompute bone roll matrices. A tiny round-off can straddle the original six-place rounding boundary. Preserve the original rest digest check. If it fails, compare the observed pose with one identity transform of a copy of the W04 armature. This fallback requires an exact native-precision match of world matrix, hierarchy, deform flags, bone endpoints and local matrices. No distance or angle tolerance is added. History verification remains strict. The same review commands accept sealed revisions 1 through 4.

## Material 2 and scoring revision 6

The current run uses `rinne-sheet-en/2` and `rinne-sheet-score/6`. The updated orders specify one rose per location, paired labels from the character's perspective, both skirt layers, usable UVs on the new pendants, crimson under lighting and reproducible final photographs. The order count, private sheet digest, crop coordinates, point budget and numerical cutoffs are unchanged. Previous client runs used material 1. Regrading a sealed run measures its original work and does not turn it into a new run on material 2.

* Geometry checks use independent parity directions for arms and sleeves against both skirts. A third direction breaks disagreements. The same 256 samples and surface tolerance apply. All required meshes need normalized deform weights, and both hems must respond to the exercise.
* Rest comparison includes the armature world transform, parent hierarchy, endpoints and deform flags. Identity-transform reconstruction still requires exact equality. Spelling variants with unambiguous separators and case are resolved for functional checks. Raw names stay visible to the naming check.
* Material area is grouped by original pointer. The importer matches distinct finishes one-to-one even if glTF reorders similar colors. Pendants require binding and usable UVs. Imported studio cameras or lights and malformed GLB paths fail interchange.
* Host receipts cover every preview size. Formal delivery uses the signed 1024 PNGs. The render cache includes the scene digest, so later source changes cannot borrow a prior pixel match. Client re-encoding is independently audited on the transport trace.
* Use `regrade` with sealed scoring revisions 1 through 5. `compare` validates same-version pairs and their W05 seals before measuring W06 alone. Preserve the original scores and record the version of the scorer used for each comparison.
