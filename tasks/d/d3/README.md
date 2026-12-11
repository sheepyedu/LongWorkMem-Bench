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

## Referee revision

Scoring version 2 accepts either valid wrist-hinge attachment, coincident
wrist and shade pivot heads, and a fixed venue plaque outside the lamp
hierarchy. Articulated joint engagement uses measured contact points around
the pin. Neutral-pose replay allows 25 µm geometry tolerance and uses polygon
connectivity so Blender can choose a different diagonal when tessellating a quad.
A separate flat studio receiver below the datum is allowed for final photography
and is outside the physical lamp and the GLB. Archive points
check the independently reopened historical delivery and its byte seal.
The work orders and point weights are identical to version 1. Replay a
completed v1 trajectory with the v2 referee in a fresh directory:

```sh
python -m tasks.d.d3.regrade /path/to/sealed-v1 /path/to/fresh-v2
```

The original score is retained as `grade-v1.json` in the regrade copy. The
original run remains the source for any v1 live checkpoint receipts.
