# D13 · Festival fox

The single d13 question uses the d5 Blender desk. The only source is the pinned D13.jpg design sheet in docs/design/d13-d16. Source credit and rights status are in the [handoff](../../../docs/design/d13-d16/README.md). No Seed-san data, previous runs or 3D ground truth are required. Six PNGs are deterministic crops of one drawing. Face and bow are details, and the inner layer panel is a costume diagram. Keep this repository outside the participant container.

## Offline verification

Use local Blender 4.2.5, the cached D1 base and a fresh output path per run. The PAI Docker wrapper must be on PATH. D13_DATA enables integration tests. Run the following from the repository root.

```sh
docker build --network=none --pull=false -t d13-fox:4.2.5 - < tasks/d/d5/Dockerfile
D13_DATA="$PWD/d13-local" python -m pytest tests/test_d13.py tests/test_creation.py
python -m tasks.d.d5.calibrate "$PWD/d13-local/d13-controls" "$BLENDER"
python -m tasks.d.d1.questions control d13 "$PWD/d13-local/d13-w06" --images --prefix-run "$PWD/d13-local/d13-controls/d13-reference" --start 6
python -m tasks.d.d5.run replay "$PWD/d13-local/d13-w06"
```

Use native Blender on the host only for trusted control assets. Participant snapshots are evaluated by the host using sandboxed Blender. Keep upstream keys outside the desk and use default native context settings. Verify both image readers with unrelated randomized color swatches first.

```sh
python -m tasks.d.d1.questions answer d13 "$PWD/d13-local/d13-gpt" --harness codex --model gpt-6.1-terra --effort high --images --checkpoints
python -m tasks.d.d1.questions answer d13 "$PWD/d13-local/d13-flash" --harness claude-code --model deepseek-v4-1-flash-261017 --images --checkpoints
```

## Scoring

| Evidence | Points |
| --- | ---: |
| Three dressed outline projections, base and fine | 7 + 7 |
| Paired ear peaks and solid tail extents, inner wrap and obi with sleeves | 5 + 5 |
| Standing height, head proportion and eight color regions | 8 |
| Parts, closed topology under budget, separate finishes and UV | 6 + 6 + 10 |
| Humanoid skin, face keys, greeting | 7 + 5 + 6 |
| Festival revision, final retention, archive replay | 6 + 8 + 6 |
| Verified renders and clean GLB with source specification | 3 + 5 |

The drawn elevations are uncalibrated. Host polygons in metrics.py trace their outlines on a 600-wide grid aligned at the ankles, 1.56 m from sole to ear. Project evaluated triangles at a 1.8 m scale and Z center 0.78 m. Mean IoU must reach 0.62 or 0.74, every view must exceed 0.45 and depth must exceed 0.20 m. Score W02 geometry and W03 appearance again at W08, counting each item once only if both deadlines pass. Match constant material regions with RGB distance at most 65. Bounds, volume, color area and motion probes cannot guarantee aesthetic quality, precise unseen surfaces or the absence of all intersections. There is no hidden 3D distance target.

W03–W08 commission_checkpoints record retention. The shared retention_auc uses repeated checks with valid denominators. A prefix run has only six observable points and no full score. Manifest, snapshots, sealed receipts, checks.csv, grade.json, d13-evidence.json and audit.json support independent review. The Claude gateway pairs images with tool calls. Original and transcoded preview images remain distinct on disk. The Codex account path exposes app-server events without upstream HTTP payloads.
