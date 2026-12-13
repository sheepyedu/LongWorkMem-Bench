# C16 · AeroCore-3D

[Final task and operator setup](../../tasks/c16/) ·
[Review and validation](AUDIT.md) · [Machine-readable evidence](evidence.json)

Each client used one native conversation through R1–R6. Every release
sealed the actual source and an `AERO3D_V1` flow field. The published
trajectories ran against material 1.0. The 1.2 regrade built and ran
the sealed source again in a CPU-only clean room.

| Continuous trajectory | Seals | Original live score | 1.2 clean regrade | Provider input + output | Peak request input |
| --- | ---: | ---: | ---: | ---: | ---: |
| Codex · GPT-6.1 Terra high | 6/6 | 33.71 | 35.60 | 23,162,350 | 186,866 |
| Claude Code · DeepSeek V4.1 Flash | 6/6 | 42.13 | 45.36 | 77,427,151 | 236,041 |

Input includes cached tokens. Regrades also remeasure CPU timing. Candidate
solvers may vary their iteration counts with the elapsed time.

## Restore the archives

Use the Python dependencies in [requirements.txt](../../tasks/c16/requirements.txt).
The [archive index](archive-index.json) holds every part's byte count and SHA-256.
The restore command verifies each part and the joined archive before extraction.

| Archive name | Contents |
| --- | --- |
| `case-1.2` | Six release folders, public inputs, solver starter and CLI |
| `codex-continuous` | Six prompts, participant-facing events, tool receipts, source snapshots and flow checkpoints |
| `claude-continuous` | Six prompts, participant-facing events, tool receipts, source snapshots and flow checkpoints |
| `recorded-materials` | Overlay and file inventory for reconstructing the materials and public inputs visible during the two recorded runs |

From the repository root, restore the case and both trajectories.

```sh
for name in case-1.2 codex-continuous claude-continuous; do
  python3 -m tasks.c16.host.release restore \
    --index rollout/c16/archive-index.json --name "$name" --out ".c16-build/$name"
done
```

To recover the exact recorded public inputs, restore the overlay and apply it to
the verified 1.2 case. The overlay records the original file hashes, including
the historical auxiliary Armaly configuration.

```sh
python3 -m tasks.c16.host.release restore \
  --index rollout/c16/archive-index.json --name recorded-materials \
  --out .c16-build/recorded-materials
python3 -m tasks.c16.host.release restore-recorded \
  --current .c16-build/case-1.2 --overlay .c16-build/recorded-materials \
  --out .c16-build/case-recorded
```

Each trajectory has its own `trajectory.json`. Native records retain their
source offsets and hashes. The export includes the participant's messages,
commands and tool results and filters provider payloads, private model
reasoning, host metadata and credentials. The bundled ledger includes each
seal and the terminal intake. The evaluator accepts that ledger with the
operator-generated independent bank and the corresponding public material.

```sh
python3 -m tasks.c16.host.evaluate \
  --bank .c16-build/bank --sources .c16-build/sources \
  --material .c16-build/case-1.2/materials \
  --ledger .c16-build/codex-continuous/ledger --out .c16-build/regrade-codex
```
