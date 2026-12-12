# D17 · Little Red Riding Hood

The d9 adapter runs one ten-order commission. Start from the repository root. Python 3.11 with Pillow 11.1.0 and NumPy 1.26.4 must match the offline image. The build context contains only these packages and their libraries. Preload the D12 Blender 4.2.5 CPU image first.

```sh
mkdir -p d17-local/build/site
site=$(python -c 'import site; print(site.getsitepackages()[0])')
cp -r "$site"/{PIL,pillow.libs,numpy,numpy.libs} d17-local/build/site/
docker build --network=none --pull=false -t d17-redhood:4.2.5 -f tasks/d/d9/offline/Dockerfile d17-local/build
export D17_MATRIX="$PWD/d17-local/d17-matrix"
mkdir -p "$D17_MATRIX"
for c in reference blank bypass-canvas-png redraw-whole-canvas-w04 forgot-2d-revision-in-3d color-drift-2d-3d; do
  python -m tasks.d.d9.run control "$D17_MATRIX/d17-$c" --control "$c" --images
done
for n in 4 7; do
  python -m tasks.d.d9.run control "$D17_MATRIX/d17-iso$n" --control reference --images --mode isolated-turn --start "$n" --prefix-run "$D17_MATRIX/d17-reference"
done
python -m pytest -q tests/test_d17.py tests/test_creation.py
python -m tasks.d.d9.calibrate "$D17_MATRIX"
```

On managed PAI Docker use the repository's scripts/variance_docker.py shim named docker beside a docker-board symlink to the managed CLI. Point TMPDIR at a bind-mountable D17 directory. The native Codex request recorder from d4/record_codex.py may be placed first on PATH as codex with the real CLI later on PATH. Only outbound request bodies are recorded. Keep the host gateway key and URL in CREATION_UPSTREAM_KEY and CREATION_UPSTREAM_URL only for the Claude host process.

## Native image condition

Run the image probe on both routes before commissioning either model. It draws randomized colored disks and requires correct recognition through the three viewing tools across an actual native tool change. Preserve all failure receipts and stop if either route fails. The Ark deployment for DeepSeek 4.1 Flash is the ID in d1/questions/ark.yml. The Codex account must have access to gpt-6.1-terra. No client context overrides are needed.

```sh
python -m tasks.d.d9.image_probe d17-local/d17-probe-terra --images --harness codex --model gpt-6.1-terra
python -m tasks.d.d9.image_probe d17-local/d17-probe-flash --images --harness claude-code --model deepseek-v4-1-flash-261017
python -m tasks.d.d9.run live d17-local/d17-terra --images --harness codex --model gpt-6.1-terra
python -m tasks.d.d9.run live d17-local/d17-flash --images --harness claude-code --model deepseek-v4-1-flash-261017
```

Each run has one native thread. Only the seven canvas tools are available before W06. Canvas coordinates originate at top left. Colors are sRGB hex. Layer order starts at zero. The trusted ledger is in receipts/canvas_ops.jsonl and the desk signs both sheets and the W08 blend automatically. In 3D only scene, previews, exports, notes and scratch are writable. All queries and grading probes run without network access inside their respective rendering containers. Host-side scoring reads the sealed evidence and replays operations independently.

The public manifest is an object with features (array of added object names) and sha256 (mapping of all thirteen relative artifact paths to hex digests). A control losing the entire revision also loses sync, final retention and golden-metal interchange. Expected controls in the listed order are 100, 0, 94, 92, 69 and 92.

For each live run reproduce W04 and W07 with the original live arguments plus --mode isolated-turn --start N --prefix-run ORIGINAL and a fresh output directory. Run python -m tasks.d.d9.compare ORIGINAL ISOLATED to compute reminded minus continuous points. Isolated scores use observed_points. Verify full runs with python -m tasks.d.d9.offline_replay RUN. Submit final_sheet.png, neutral-00.png and neutral-02.png in order to python -m tasks.creation.visual_review review --task 2d-to-3d with an independent judge. The three 1–5 ratings stay separate from deterministic grading.

Measurements use spatial masks and used material slots. Pose checks sample the rig, hand proximity and selected collision pairs. These tests alone cannot certify illustration quality, exact anatomical expression or every possible intersection.

## Score 2 and archived submissions

New runs use redhood-en/2 and redhood-score/2. The original adapter is archived at a2204cc. To review a completed v1 or v2 run without editing its metadata, run
`python -m tasks.d.d9.review RUN SEPARATE_OUTPUT`. The reviewer verifies seals, reopens files, requires an exact match to the original measurement report, and writes a second checks.csv and adjudication.json. It rejects any change to an individual weighted control award.

This pass resolves the red original separately from the apron requirement. It locates newly visible gold in the composite and excludes cover pixels from the wicker comparison. It recognizes separately registered matching ear pairs, trim and cloth using spatial bounds and material evidence. Consistent inward winding remains a surface-quality issue but does not make a closed accessory open. The geometry check for the thirteen core meshes, all weights and numerical limits are unchanged. A comparison of full and isolated runs must use the same review version for each pair.

The regular scorer now includes these corrections. If the W10 scene digest differs from W09, it must also reproduce all six approved images pixel for pixel. To compare a reviewed v1 run against a second offline pass use `python -m tasks.d.d9.offline_replay RUN --review-dir SEPARATE_OUTPUT`. For a reviewed pair use `python -m tasks.d.d9.compare ORIGINAL ISOLATED --review-dirs FULL_REVIEW ISOLATED_REVIEW`.

[Gold build](gold/) · [Released results](../../../docs/results/d17/) · [Trace indexes](../../../rollout/d/d17/)
