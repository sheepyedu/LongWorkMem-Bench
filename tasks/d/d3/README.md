# D11 · Articulated exhibition lamp

D11 is one fixed eight-window English commission. The work progresses from
editable solids through a signed Blender edition, a new venue prop, a four-pose
shade revision and a complete handover. Phase checks use frozen files and a fresh
Blender process. Participant tools expose objective measurements and optional
256 px previews. The rubric and receipts are stored outside the participant desk.

## Run and replay

Use AMD64 CPU Docker and the same SHA-256-verified offline Blender image as D1.

```sh
docker build --platform linux/amd64 -t lwm-d1-blender:4.2.5 tasks/d/d1
python -m tasks.d.d1.questions list
python -m tasks.d.d1.questions preview d11 /path/to/fresh-d11-preview
python -m tasks.d.d3.run control /path/to/fresh-reference --control reference
python -m tasks.d.d3.run replay /path/to/fresh-reference
```

A DockerBoard installation may require the existing privilege wrapper in
`scripts/variance_docker.py`. Verify no network, writable desk areas only,
zero capability bounding/effective sets and no-new-privileges inside the task.
Model credentials remain in the host launch environment.

```sh
python -m tasks.d.d1.questions answer d11 /path/to/terra \
  --harness codex --model gpt-6.1-terra --checkpoints
python -m tasks.d.d1.questions answer d11 /path/to/deepseek \
  --harness claude-code --model deepseek-v4-1-flash-261017 --checkpoints
```

The Codex account is the default. For an already configured OpenAI-compatible
Responses endpoint, use `tasks.d.d3.run live ... --provider openai-responses`
and the host variables documented in CPU-DEV. Claude Code uses
`CREATION_UPSTREAM_URL` (full Chat Completions URL) and
`CREATION_UPSTREAM_KEY`. Use `--images` for image tool feedback when the
harness and provider support it. Add `--prefix-run LONG` to the same question
command for a fresh W06 alone. The direct CLI also needs `--mode isolated-turn`.
Compare matching runs with `python -m tasks.d.d3.compare LONG SHORT`. Both
runs use the same model, image and harness settings and the same qualifying W05
snapshot. The isolated run produces observational points.

## Acceptance

Review `checks.csv`, `review/d11/`, `context-audit.json`,
`per_window_metrics.csv` and optional host-only `stage-acceptance`. Keep native
traces, snapshot seals and the manifest together. Run `python -m tasks.d.d3.calibrate /path/to/fresh-matrix --jobs 2` for the
offline calibration matrix. The reference aims at 100,
and the empty control at 0. Named controls isolate out-of-envelope storage,
unbalanced shade revision, enlarged base, leaked plaque, changed history, bad
formats, scaling tricks, copied rendered views, final pose regression, incorrect
side turn, contained collisions, floating support and altered GLB animation.

The lamp is a rigid-body static model. Joint engagement is allowed only in the
local neighborhood of the named mechanical pivot. Pose acceptance examines the
four registered static states. It does not model the motion path between them,
material stress, inertia or dynamic stability.

## Fabrication and switch operation

Release `d11-lamp-v1.0` uses `lamp-exhibition-en/3` and
`lamp-exhibition-score/4`. W01 specifies eleven solids within 8,000 triangles.
In each commissioned pose the arms must physically reach the base, elbow and
wrist, and the wrist must reach the shade. The allowed running gap is 0.5 mm
within 35 mm of each pivot. The same gap limit applies to the moving ballast
connection. The socket must reach the wrist or shade within 1 mm.

The iron shade contributes its actual solid volume at 7,800 kg/m³. The host
samples 24 azimuths at seven stations through the middle 60% of the axial
depth, measuring wall thickness along the surface normal. End samples sit
just inside the band to avoid ambiguous normals on seam edges. The target
is 1.20 ± 0.20 mm before and after enlargement. The forward opening,
hollow glass, wire filament and brass socket are checked separately.

Select `lamp__root__button` in Blender and change the integer custom property
`power` between 0 and 1. The cap travels 2.0 ± 0.2 mm on a post integral to
the base. Post radius is 2–5 mm, radial clearance 0.05–0.80 mm and minimum
engagement 0.8 mm even when raised. With script auto-execution disabled, the
host cycles ON → OFF → ON in each pose, checking the guide, seating, travel
and filament emission. The GLB carries the static ON appearance and four clips.

## Scoring

| Window | Checks and points | Total |
| --- | --- | ---: |
| W01 | Editable white model 3 | 3 |
| W02 | Base contact 2, topology and budget 4 | 6 |
| W03 | Rig 4, mechanical connections 4, storage 3, working geometry 3, initial clearance and balance 2 | 16 |
| W04 | Materials 3, wall gauge 4, incandescent assembly 4, power cycle 2, guide 2, UVs 2 | 17 |
| W05 | Plaque 2, yaw 3, connected and balanced reading pose with clearance 3 | 8 |
| W06 | Heavier enlarged shade 6, ballast edit 2, balance 3, connections 3, guide 2, retained fabrication 4, pose geometry and clearance 4 | 24 |
| W07 | Six witnessed studio views 3 | 3 |
| W08 | Commission 6, protected base and plaque 4, archive reopen 3, archive integrity 5, GLB and spec 5 | 23 |
| **Total** | **30 weighted checks** | **100** |

The five W03–W07 retention observations carry zero points. W08 compares the
archive to the host's W04 receipt and reopens it independently. The [control
matrix](../../../rollout/d/d11-calibration.json) records the failed weighted
checks for each submission. Run calibration and grading on the host. Keep
source, controls and receipts outside the participant workspace.

## Comparing historical submissions

To diagnose an earlier eleven-part submission, use a sealed, complete
material v2 / scoring v3 run and a fresh directory.

```sh
python -m tasks.d.d3.regrade /path/to/sealed-material-v2 /path/to/fresh-diagnostic
```

The host verifies the seals, copies frozen evidence and writes `checks.csv`
and `diagnostic.json`. The earlier work orders omitted the connection and
guide dimensions. Keep diagnostic points separate from live release results.
The earlier eight-part referee remains available at commit `8568119`.
