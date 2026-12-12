# D14 · Kiki the Cyber Squirrel

D6 is the adapter for a single eight-order English D14 commission. See the [public entry](../d1/questions/d14/) and the [original reference](../../../docs/design/d13-d16/D14.png). Kiki's Reference Sheet by Tyson Tan, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Changes include native-resolution crops and a simplified procedural 3D calibration adaptation with poses, lighting and powered materials. Share adaptations with attribution, change notice and the same or a compatible licence.

[Gold edition](gold/) · [Sealed results and trace indexes](../../../rollout/d/d14/) · [Calibration](../../../rollout/d/d14-calibration.json)

## Acceptance on an AMD64 CPU host

Use Python 3.11, Pillow, pytest and the verified [Blender image](../d1/README.md). Use a private fresh RUN directory and a writable TMPDIR within it. For PAI DockerBoard put scripts/variance_docker.py on PATH as docker and point LWM_DOCKER_CLI at the original CLI. No network is needed to extend the preloaded image. The participant has the current work order and artwork, editable folders, and public tools only. Keep the source tree and all host receipts outside that desk.

```sh
docker build --network=none --pull=false --platform linux/amd64 -t d14-blender:4.2.5 tasks/d/d6/offline
python -m tasks.d.d1.questions preview d14 "$RUN/d14-preview" --images
export D14_MATRIX="$RUN/d14-matrix"
python -m tasks.d.d6.calibrate "$D14_MATRIX" --jobs 2
python -m pytest -q tests/test_d14.py tests/test_creation.py tests/test_d11.py tests/test_d12.py
ref="$D14_MATRIX/d14-reference"
python -m tasks.d.d6.run replay "$ref"
python -m tasks.d.d6.offline_replay "$ref"
python -m tasks.d.d1.questions control d14 "$RUN/d14-short" --images --prefix-run "$ref"
python -m tasks.d.d6.compare "$ref" "$RUN/d14-short"
```

The second replay mounts sealed snapshots read-only, starts fresh Blender processes inside an independent networkless grader, and compares evidence, checks and dimensions. Reference 100, blank 0, reduced tail 84 (anatomy and final retention), white metal leak 96 (protection), stand export 95 (interchange). The short run adopts the W05 snapshot and receives exactly W01 and W06. Compare the three W06 checks as of that window, excluding later effects. The comparison requires the same model, harness, revision and image plus an unpowered W05 with plinth and poses. Only a prefix that passes every W01–W05 check qualifies. A failed baseline retains its paired measurements for diagnosis and lists the failures in `prefix_issues`.

## Native visual runs

Freeze after the offline gates. Put the executable record_codex.py on PATH as codex before the native CLI. It selects native signed-in HTTP Responses and records only inference bodies. For Claude Code supply CREATION_UPSTREAM_URL (full Chat Completions route) and CREATION_UPSTREAM_KEY in the private host process. Both visual probes must identify independent random colour patterns through the two tools. Use default native context and archive traces privately.

```sh
python -m tasks.d.d6.vision_probe "$RUN/d14-probe-a" codex gpt-6.1-terra
python -m tasks.d.d6.vision_probe "$RUN/d14-probe-b" claude-code deepseek-v4-1-flash-261017
python -m tasks.d.d1.questions answer d14 "$RUN/d14-terra" --images --harness codex --model gpt-6.1-terra --effort high --checkpoints
python -m tasks.d.d1.questions answer d14 "$RUN/d14-flash" --images --harness claude-code --model deepseek-v4-1-flash-261017 --checkpoints
```

For each ablation repeat the corresponding answer command with a fresh output and `--prefix-run LONG`, then run `python -m tasks.d.d6.compare LONG SHORT`. Inspect checks.csv, context-audit.json, review/d14/evidence.json and the per-window acceptance records. Image receipts use source PNG hashes. An ordinary W07 resave requires a pixel-identical rerender. Client display encodings never determine points.

## Scoring and limits

| Window | Binary checks | Points |
|---|---|---:|
| W01–02 | Thirteen closed named meshes under one root, proportions, ears/emblem/tail, outward polygon budget | 6+6+10+6 |
| W03 | Applied palette and UV area | 10+4 |
| W04–05 | Skin, expression and tail chain, supported hero and sweep | 8+8 |
| W06 | Energy isolation, gunmetal with clearance, protected surfaces through handover | 8+8+4 |
| W07 | Six witnessed Cycles views | 3 |
| W08 | Commission retention, archive hash/reopen, opening edition, GLB and spec | 6+3+5+5 |

The five earlier retention observations have zero weight. The shared audit integrates retention across windows with valid denominators. The probes use evaluated solids, per-component winding, assigned Principled sockets, bone perturbations, sampled pairwise volume overlap and frame-one displacement. Socket contacts are distinguished from free surfaces. The samples cannot certify every intersection, internal self-contact or continuous animation. The hand-drawn views are uncalibrated. Style, exact silhouette and fine details are separate from the deterministic score.

For a blind offline visual review, copy only the original and six views to anonymized paths. Run `python -m tasks.creation.visual_review review --task d6 --judge MODULE:CALLABLE --judge-id PANEL --out RECEIPT SHEET N0 N1 N2 N3 H0 H1`. Use a local evaluator taking (ordered paths, criteria, scale). The receipt is separate from the grade and identifies all seven images by digest.

## Rechecking an archived score

The native trials used material 1 and score 1. Score version 2 accounts for attached trim, pupil and petal meshes, distinguishes mechanical graphite from eye outlines, and checks motion as well as Action names in the unpowered archive. A studio may contain the external stand. Only the submitted working scene earns W06. The exported GLB is checked after import, including its own energy and joint finishes. For an unpowered working file only the authorized channel changes may differ in the exported edition.

Material 2 clarifies how to display individual references, name extra meshes, save the powered scene at rest and request a draft preview. Score version 3 checks clip identity in the GLB before import, active rig channels, a facial shape key, visible support and the motion of the raised limb. It compares protected finishes by mesh and assigned faces, accepts equivalent licence and file spellings, and uses the recorded precision at dimension and volume boundaries. The budgets, thresholds, weights and observation windows are unchanged.

Keep the original checkout and submission intact. From this checkout create a sibling review directory. The reviewer accepts completed material 1 runs from score 1 or 2. It verifies the seals and check identities and recomputes retention diagnostics. Use the original checkout for the historical score. The comparison accepts matched archived pairs and retains their actual prompts. For isolated W06, the regrade records observed points out of 20, with no full-run total. The independent container comparison takes a complete eight-window run.

```sh
python -m tasks.d.d6.regrade "$ORIGINAL" "$NEW_REVIEW"
python -m tasks.d.d6.offline_replay "$ORIGINAL" --review "$NEW_REVIEW"
```

To reduce native client output clipping, display the reference regions one at a time. An image read receipt proves a source PNG was returned by the desk. Audit the outbound request separately for client resizing, encoding or dropped images.
