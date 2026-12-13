# D4 · D12 Blind-box family

D12 is a single English ten-window commission for five standard collectibles and one hidden chase. The current release uses `blindbox-family-en/2` and `blindbox-family-score/3`. The [participant brief](../d1/questions/d12/) describes the names and catalog. All scoring, reference code and receipts remain outside the participant mounts.

The [Petit Four gold standard](gold/) includes the editable six-cat lineup, a separate shop display, the signed opening edition, six standalone GLBs, Cycles renders and replay evidence. Keep the gold files outside participant mounts.

## Reproduce

Use Python 3.11 with Pillow, an AMD64 Docker daemon and the preloaded SHA-256-verified [D1 image](../d1/README.md). The extension has no downloads. On managed PAI, use the existing scripts/variance_docker.py wrapper as docker with LWM_DOCKER_CLI pointing at the original executable. Put all scratch files in a private D12 TMPDIR. Run from the repository root.

```sh
docker build --network=none --pull=false --platform linux/amd64 -t d12-blender:4.2.5 tasks/d/d4/offline
python -m tasks.d.d1.questions list
python -m tasks.d.d1.questions preview d12 "$RUN/d12-preview"
python -m tasks.d.d4.calibrate "$RUN/d12-matrix" --jobs 2
D12_MATRIX="$RUN/d12-matrix" python -m pytest -q tests/test_d12.py tests/test_creation.py tests/test_d11.py
ref="$RUN/d12-matrix/d12-reference"
python -m tasks.d.d4.run replay "$ref"
python -m tasks.d.d4.offline_replay "$ref"
python -m tasks.d.d1.questions control d12 "$RUN/d12-short" --prefix-run "$ref" --control reference
python -m tasks.d.d4.compare "$ref" "$RUN/d12-short"
```

The offline replay repeats Blender probes in one independent grader container with read-only snapshots, no network and no Docker socket. Its Python runtime needs compatible CPython 3.11 Pillow binaries on the host. Compare the full evidence digest, checks CSV and dimensions. The ordinary desk runner verifies all seals, invokes a fresh container per probe and records the audit.

## Model runs

Run after calibration and freezing. Use a fresh path per run, a single client session with default native context, and the same text-only tool condition for both models. Add `--images` to Codex when running a separate visual condition. For request-level audits symlink the executable `tasks/d/d4/record_codex.py` to `codex` in a private PATH directory ahead of the native CLI. The launcher requests HTTP Responses via native sign-in and saves inference JSON bodies only in trace/codex.stderr. Check capture coverage against native token updates. The Claude Code gateway writes trace/api-*.json using host-only CREATION_UPSTREAM_URL and CREATION_UPSTREAM_KEY. Keep all raw runs private.

```sh
python -m tasks.d.d1.questions answer d12 "$RUN/d12-terra" --harness codex --model gpt-6.1-terra --effort xhigh --checkpoints
python -m tasks.d.d1.questions answer d12 "$RUN/d12-flash" --harness claude-code --model deepseek-v4-1-flash-261017 --checkpoints
```

Only W01 supplies the signed contract and roster. W06 and W08 refer back to the affected tiers. For matched ablation use the same answer command with a new path and `--prefix-run LONG`. The isolated prompt contains W01 and W08, with the identical sealed W07 scene and its predecessors. The comparison verifies seals, the exact prompt and W07 readiness, reopens both W08 scenes and reports short minus long across five checks worth 30 points in total. It stops at W08 to keep later changes out of the comparison. The ten-window grade still checks preservation through W10. A reference comparison verifies the protocol only.

## Host scoring

| Group | Weighted checks | Points |
| --- | ---: | ---: |
| Six seats, ground/contact, proportions and props, topology and UVs | 24 | 30 |
| Shared master and isolated exceptions | 1 | 12 |
| Batch glaze, ring rollback, exempt head yaw | 3 | 24 |
| Matte, chase finish and other standard figures | 3 | 14 |
| Signed file and intact opening edition | 2 | 10 |
| Studio and interchange | 2 | 10 |

The first geometry delivery and the final state must both pass. The W07 promotion, lineups, early material checks and repeated final observations add zero weight. Stage acceptance reports are provisional until the final snapshot. Pointer classes come from the original Blender material objects in each process. The geometry checks use evaluated meshes, component orientation, nonzero UV area, four paw contact zones, a deterministic D1 overlap volume estimate and shape/location proxies for accessories. Finite sampling cannot certify all fine intersections or artistic fidelity. Bones are exercised and restored in memory. The signed archive is hashed every round from W04 and compared to an independent reopen. The renderer controls framing, resolution and angles, uses the saved studio lights and records the scene and PNG hashes outside the desk. GLB checks accept a uniformly recentered root and a skinned bind pose. Catalog order, ID/tier case, relative filename or exports prefix and optional metadata are immaterial. Duplicate IDs, duplicate JSON keys, traversal paths and non-boolean exemption values fail.

Reference and blank score 100 and 0. Independent material copies lose 12. The transient leak updates the matte product through the shared master and then splits the damaged material, isolating the 5-point finish failure. A remaining pointer leak also fails architecture. Removing every ring loses 8. Exporting the cover loses 6. See `checks.csv`, `review/d12/evidence.json`, `audit.json` and `context-audit.json` for evidence.

## Version history and replay

Material revision 2 specifies a main `__prop` per figure, bare bases before the promotion, an untrimmed opening edition and removal of all standard trim. The signed exception stays in the opening contract. The later batch and rollback orders refer to it by role.

Score revision 3 checks neutral initial orientation, all five opening finishes, the signed roster and all six expected image paths at both W09 and W10. It distinguishes reserved roles from unrelated names such as `ringlet`, checks for surviving repainted W07 trim and matches each exported material slot at most once. Host and independent probes apply the same report validation. The 35 weighted checks, their points and physical thresholds are unchanged. See the [calibration and sealed replay results](../../../rollout/d/README.md).

Score revision 2 retained the geometry naming requirement. The preservation, archive and export checks compare actual inventories, including every detail submitted under a noncanonical suffix. The studio requires visible subjects and a signed PNG per view. If another save changed the scene hash, a new render from the sealed W09 scene must match every RGBA pixel of that same signed PNG. Both the fresh host probes and offline grader support this check. The original score remains part of the audit.

Use a new directory outside the original run. The input must be a complete sealed material revision 1 run with scoring revision 1 or 2 and the original image available. The first command also accepts completed isolated W08 runs, which yield only observational points. The independent offline comparison requires all ten windows.

```sh
python -m tasks.d.d4.regrade "$ORIGINAL" "$RUN/d12-review"
python -m tasks.d.d4.offline_replay "$ORIGINAL" --review "$RUN/d12-review"
python -m tasks.d.d4.compare --historical "$ORIGINAL" "$ORIGINAL_SHORT"
```
