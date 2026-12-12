# 3D design rollouts

Use the public question IDs `d01` through `d11` for rollout folders. Keep the manifest, checkpoint scores, frozen evidence and native trace together. Record the variant and whether the model received image tool results. [Question catalogue and replay commands](../../tasks/d/d1/questions/).

## D11 · Release d11-lamp-v1.0

The [single eight-window lamp commission](../../tasks/d/d3/) uses material
`lamp-exhibition-en/3` and scoring `lamp-exhibition-score/4`. All 30
[calibration submissions](d11-calibration.json) met their expected outcomes.
The reference scored 100 and the empty desk scored 0. A separate reference
through the question launcher reproduced all eight checkpoint totals and the
entire grade on replay. Its full and isolated W06 each earned 24/24.

| Historical model and harness | Live v2 material, v3 scoring | Same frozen artifacts under v4 scoring |
| --- | ---: | ---: |
| Codex · GPT-6.1 Terra | 100 | 80 |
| Claude Code · DeepSeek 4.1 Flash | 52 | 67 |

These runs predate the signed physical connection and button guide requirements.
The last column is for referee diagnostics only. The revised probes detect
floating assemblies and avoid sampling a shade crease as a sidewall.

| Evidence | SHA-256 |
| --- | --- |
| Calibration matrix | `0fe8ca93b1a945b73e465fbf5d40297b2f80c17bf4c0d894679eb5c4568b040f` |
| Independent reference checks.csv | `2b08b54560f6cb41564569404d69b035daae6d2729b10b6addb71573fcf3fcf0` |
