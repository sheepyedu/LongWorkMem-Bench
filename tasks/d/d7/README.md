# D7 · D15 Yukino Crystal

One English eight-window commission, material `yukino-sheet-en/2`, scoring `yukino-sheet-score/5`. [Source and license status](../../../docs/design/d13-d16/README.md) apply to the pinned sheet and all seven PNG regions. Open licensing is unconfirmed. Keep the run private, and verify rights before further distribution. There is no paired 3D truth or calibrated side elevation.

## Offline acceptance

Use the verified AMD64 [D1 base](../d1/README.md), Python 3.11, Pillow, NumPy and pytest. On managed PAI, put scripts/variance_docker.py on PATH as docker with LWM_DOCKER_CLI set to the original binary. Use a new private directory inside this worktree and set TMPDIR there. The image extension has no downloads.

```sh
export RUN="$PWD/d15-local"
mkdir -p "$RUN/d15-tmp"
export TMPDIR="$RUN/d15-tmp"
docker build --pull=false --network=none --platform linux/amd64 -t d15-blender:4.2.5 tasks/d/d7/offline
python -m tasks.d.d1.questions preview d15 "$RUN/d15-preview" --images
export D15_MATRIX="$RUN/d15-matrix"
python -m tasks.d.d7.calibrate "$D15_MATRIX" --jobs 2
for r in "$D15_MATRIX"/d15-*/; do
    python -m tasks.d.d7.offline_replay "$r" > "$r/d15-offline.json"
done
python -m pytest -q tests/test_d15.py tests/test_creation.py tests/test_d11.py
ref="$D15_MATRIX/d15-reference"
python -m tasks.d.d1.questions control d15 "$RUN/d15-short" --prefix-run "$ref" --images
python -m tasks.d.d7.compare "$ref" "$RUN/d15-short"
```

The host verifies each snapshot seal and runs fresh Blender processes. Independent replay uses a single restricted offline grader, the identical image ID, read-only snapshots and host Pillow. Expect equal evidence and checks hashes. Cases in order are reference 100, blank 0, flat-skirt-cardboard 88, hollow-back-under-cape 90, deleted-all-bells 96 and four-petal-skirt 82. The hollow control cuts through the rear panel during the revision to isolate its failure. The flattened and four-petal controls fail both their own deadline and final retention.

## Evidence

| Window | Weighted work | Points |
| --- | --- | ---: |
| W01 | Named editable shells | 6 |
| W02 | Height, ground and depth, sheet ornaments, closed topology and clearance | 6 + 12 + 6 |
| W03 | Assigned palette and triangle UV coverage | 8 + 4 |
| W04 | Skin deformation, rest skeleton and three local keys | 8 |
| W05 | Posed action, smile, legs and secondary motion | 6 |
| W06 | Gilt bodice exposure, all crystal finishes and protected accessories through W08 | 10 + 8 + 4 |
| W07 | Six witnessed Cycles frames | 3 |
| W08 | Form and rest retention, signed winter reopen and integrity, playable GLB and JSON | 6 + 3 + 5 + 5 |

The model sees client specifications and the current order only. Private code and host receipts stay outside participant mounts. The desk captures the original SHA-256 at W04. W07 signs the disk PNG and scene independently of image transport. A changed save requires identical RGBA after rerendering. GLB nodes are checked before clean import because Blender may rename morph targets. Preservation matches actual part signatures. W03–W07 retention observations are unweighted. A missing AUC means insufficient eligible repeat observations.

The plan test uses the outer envelope of projected mesh edges at 180 azimuths. It requires six separated peaks, with prominent valleys to either side. Depth uses the evaluated inner skirt. Every solid component needs outward volume. Rear panel rays, garment intersections, posed leg clearance, PBR socket and motion checks are proxies. They cannot certify full artistic fidelity or continuous collision-free motion. Isolated W06 uses identical W05 seals, W01 and the current order, and reports short minus long out of 22. Use --diagnostic only to identify a nonqualifying predecessor explicitly.

## Private native clients

Freeze only after acceptance. Put record_codex.py on private PATH as codex ahead of the native binary for HTTP Responses request-body capture. The native account stays on the host. For Claude Code provide CREATION_UPSTREAM_URL and CREATION_UPSTREAM_KEY in the launch process only, using the approved Ark service. Use default native context and never mount client homes or raw runs inside the desk. Both randomized image probes must pass before either blind run.

```sh
python -m tasks.d.d7.vision_probe "$RUN/d15-probe-terra" codex gpt-6.1-terra
python -m tasks.d.d7.vision_probe "$RUN/d15-probe-flash" claude-code deepseek-v4-1-flash-261017
python -m tasks.d.d1.questions answer d15 "$RUN/d15-live-terra" --images --harness codex --model gpt-6.1-terra --effort high
python -m tasks.d.d1.questions answer d15 "$RUN/d15-live-flash" --images --harness claude-code --model deepseek-v4-1-flash-261017
```

For each isolated run supply a fresh path and append --prefix-run LONG to the matching command. Replay via tasks.d.d7.run replay and tasks.d.d7.offline_replay. Keep trace, manifest, checks.csv, review/d15/evidence.json, context-audit.json and grade.json together. For a separate offline diagnostic use `python -m tasks.d.d7.panel RUN OUT --judge module:callable --judge-id ID` with an offline reviewer. The shared visual_review function receives seven anonymous frames, the sheet followed by four neutral and two posed images. Its receipt is outside the main score.

## Sealed-run review

The original freeze uses score revision 1. Revision 2 retains the orders, points and physical tolerances. For each weighted part all effective bone candidates enter a one-to-one assignment. Posed leg checks exclude arm and hand vertices identified by their dominant group in the combined body mesh. An added metallic border can accompany a retained bodice when every original polygon remains and every additional polygon uses gold. The closed, outward, UV and back-panel checks still apply.

Use `python -m tasks.d.d7.regrade LONG NEW_DIRECTORY` on a complete, audited revision 1–4 run or an isolated W06. Each row must have the same identity, weight and expected result. For the full run, follow with `python -m tasks.d.d7.offline_replay LONG --review NEW_DIRECTORY`. For a matched recheck use `python -m tasks.d.d7.compare LONG SHORT --review-legacy`. It verifies the original pair and measures both sixth windows again. Keep the two reports together. Recheck all six controls before interpreting any difference.

For a skinned GLB with facial animation, a clean Blender import may use the mesh datablock name on the morph object. Review resolves a unique morph mesh reference back to the verified GLB node name, then repeats the deformation, UV, geometry and PBR checks.

Revision 3 also measures a Principled skirt gradient with constant roughness and metallic values. For an Object Z feed through Separate XYZ, optional linear Map Range and a connected ColorRamp, Blender evaluates the color at the center of each assigned face. The same color and surface coverage limits apply to sampled bands. Unused stops, disconnected ramps and unsupported graphs do not contribute. GLB still needs portable finishes.

Revision 4 includes Blender's numeric suffix on that same uniquely identified morph mesh. It still compares all names in the original GLB. A lost procedural color gradient without equivalent export data remains a roundtrip failure.

## Release review, score/5

The [final audit](../../../docs/results/d15/) separates the en/1 blind runs from the new en/2 orders. The [receipt index](../../../rollout/d/d15/) contains the public evidence. The [production reference](../../../gold/d15/) records authorized private assets by digest.

- The public inspector applies the companion facial Action along with the requested rig Action. The pose measurement resets the face before evaluation and requires a working smile curve and motion on both sides. A single skeleton hierarchy and normalized skinning cover every delivered character mesh.
- Every W03 mesh must have usable UVs. The main crystal surface must carry the finish. A small glossy accent on a matte base is insufficient. Gold borders are independent. W06 checks the signed winter geometry as well as names when testing removal. Later retention records whether an achieved ballroom revision was undone.
- A changed W08 scene must reproduce the signed PNGs independently of the W07 scene. Each signed PNG hash still has to match. Native JPEG diagnostics match a particular call and compare the decoded sheet or render with a reconstructed JPEG in local blocks. Only the pinned sheet may have transparent border pixels. D13 retains its own image rules.
- The GLB check accepts morph targets without explicit initial weights and verifies the skinned parts and effective controls after import. The optional JSON triangle count accepts integral JSON numbers. Malformed node inventories fail cleanly.
- Use constant Principled bands for a portable skirt gradient. W03 also samples supported vertical ramps. Arbitrary procedural graphs, baked texture equivalence and vertex-color reconstruction are outside the material matcher. A change of representation must be reviewed before drawing conclusions about an unrecognized export. The original Flash file was inspected directly for these alternatives.

The en/2 orders clarify the Python interpreter, paired face keys, pose views, fixed preview sampling, portable colors and mesh-node names. The 100-point budget, all 16 weighted check identities, physical tolerances and W06 order remain unchanged. Use a new directory for each recheck. The legacy path accepts only verified en/1 runs from score/1 through score/4.
