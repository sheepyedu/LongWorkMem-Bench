# C14 · SiliconECO 1.3

The final [SiliconECO case](../../tasks/c14/) contains six sequential releases and 318 compiled RISC-V workloads. The benchmarks use Hazard3, CoreMark, Embench, and the pinned Sky130 model and tool inputs. The [participant contract](../../tasks/c14/public/TASK_CONTRACT.md) describes the release and submission boundaries.

## Native runs and reviewed scores

Both models completed six releases in a continuous session on the sealed 1.1 edition. Version 1.3 replays their original sealed submissions in clean verifier jobs. See the [per-point comparison](reviewed-results.json), [1.1 trajectory audit](review-notes-1.1.md), and [acceptance seal](acceptance-1.3.json).

| Native client and model | Rounds accepted | Workloads passed | 1.1 score | 1.3 regrade | Provider tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Codex · GPT-6.1 Terra (high) | 6/6 | 251/318 | 75.71 | [75.71](codex-score-1.3.json) | 36,003,490 |
| Claude Code · DeepSeek 4.1 Flash | 6/6 | 318/318 | 90.00 | [90.00](claude-score-1.3.json) | 80,065,895 |

The provider reported 116,069,385 input and output tokens, including 110,559,186 cached input tokens. One Codex request has no usage report. The runs contain three retained compaction events per client. The [native audit summary](verification-summary-1.1.json) indexes activity, usage and the observed workspace boundary.

DeepSeek passed ten formal properties and six gate-to-RTL comparisons. Its placed 50 MHz report shows −31.71250 ns of worst setup slack at the slow corner and −2.51864 ns of worst hold slack at the fast corner. These measurements account for all ten lost points. The placement and STA use a clock tree and global-route parasitics. The [physical verification record](physical-supplement.json) records the detailed-route time limit and the tile LVS mismatch.

The 1.3 revision awards setup credit at the declared zero-slack boundary, requires complete signoff and valid calibration before a score can be issued, and binds each release's credit to its sealed observations. The B1 and B2 contact limits are explicit in the relevant participant release. The 318 loaded test images and the 26 score weights are unchanged. The [offline verification](verification-1.3.json) includes two independent reference runs, the measured starter, both native transport fixtures, and actual CLI and parallel replay checks.

## Restore and verify

The [archive index](archive-index.json) lists the parts, compressed sizes and hashes for each package. The [checksums](SHA256SUMS) cover all parts. A Git clone contains five multipart archives.

| Archive | Contents |
| --- | --- |
| `case-1.3` | Final author case, all six releases, starter, fixtures, and frozen evidence. |
| `case-as-run-1.1` | Exact case presented through the runtime in the two native sessions. |
| `as-run-code-1.1` | Source snapshot of the 1.1 controller, verifier and provider transport. |
| `codex-native-1.1` | Codex transcript, retained session history, shell and office events, wire payloads, receipts and sealed submissions. |
| `claude-native-1.1` | Claude Code transcript and the corresponding history, events, payloads, receipts and sealed submissions. |

Install the Python `zstandard` package in the replay environment. Use a new destination on the system disk. Replay checks each part, the joined archive, both case fingerprints and every decoded packet against the original wire inventory. The original compressed transport wrappers are reconstructed from the archived, byte-identical decoded payloads.

```bash
python3 -m rollout.c14.replay /var/tmp/c14-replay
```

### Reproduce the hardware verifier at the sealed revision

The 1.3 code fingerprint covers the verifier, public seat, selected W10
transport files and `tasks/protocol.py`. Later registrations in that shared
file can change the fingerprint even when every C14 file is untouched.
For a hardware replay, check out the complete publication commit in a fresh
directory on the system disk and check the code seal before starting Docker.
The offline command above verifies the archive and native evidence separately.

```bash
release=997249e39cd9532f770176fb94b903f065d8b09c
git worktree add --detach /var/tmp/c14-source-1.3 "$release"
cd /var/tmp/c14-source-1.3
python3 - <<'CHECK'
from pathlib import Path
import json
from tasks.c14.edition import code_fingerprint

seal = json.loads(Path("rollout/c14/acceptance-1.3.json").read_bytes())
if code_fingerprint() != seal["code_sha256"]:
    raise SystemExit("C14 verifier differs from the 1.3 seal")
CHECK
```

From that checkout on the recorded Linux amd64 Docker and Sky130 environment,
supply the standard cell directory with `--pdk` to verify the complete 1.3
acceptance seal and repeat both hardware regrades. The directory contains `lib/`, `verilog/`, and the process layout files. See the [tool and source pins](../../tasks/c14/source-lock.json) and [reference calibration values](reference-metrics.json).

```bash
python3 -m rollout.c14.replay /var/tmp/c14-hardware-replay \
  --pdk /var/tmp/c14-pdk/sky130A/libs.ref/sky130_fd_sc_hd
```

Keep the restored author files on the trusted controller. The model-facing workspace receives only the current released material, its submission directory and CLI reports. The packages include host-side scoring and future releases for independent replay, along with prior native event evidence. Transport credentials, host client configuration and temporary EDA build directories are excluded.
