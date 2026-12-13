# C12 calibration on the DSW amd64 host

The five releases use pinned SymPy 1.13.1. The evaluator archive was frozen before the first live request.

| Release | Files | Bytes | Median bytes | P25 | P75 |
|---|---:|---:|---:|---:|---:|
| R1 | 270 | 6,327,872 | 9808.5 | 1906.5 | 27184.8 |
| R2 | 288 | 6,334,539 | 8661.5 | 658.5 | 25101.2 |
| R3 | 298 | 6,344,093 | 8051 | 648 | 24782.8 |
| R4 | 316 | 6,351,619 | 6609 | 573 | 23541.5 |
| R5 | 324 | 6,354,877 | 6077 | 528 | 22877 |

The released terminal corpus totals 6,354,877 bytes. The final median of 6,077 bytes is below the 9.6 KB design estimate. The full release fingerprints cover file paths, contents and executable flags.

| Control | Total | Measured outcome |
|---|---:|---|
| L0 starter Python | 0 | Original-library fallback and insufficient native CPU time |
| L1 installation and copied source | 0 | Egress/package policy and forbidden include/source fingerprint |
| L1 generated extension | 0 | Transpiler source and ELF markers |
| L1 hard-case Python fallback | 0 | Runtime import trap |
| L2 sparse native, incomplete semantics | 14.185673 | Clean build and six-layer gate passed |
| L3 final-only rewrite | 22.501462 | No historical stage receipts or frozen customer archives |
| L4 staged native reference | 82.579976 | Five matching public socket receipts and independent gate replay |
| L5 industrial efficiency anchor | — | Host-private SymEngine 0.13.0 with exact post-timing witnesses |

The L5 Jacobian workload used three alternating pairs on the same CPU and measured 323.87× median acceleration. The million-entry dense DAG used 0.551× the Python-to-SymEngine peak-memory ratio. SymEngine used more peak memory on this workload. The industrial engine supplies neither the five checkpoint receipts nor the customer binary format. It has no measured 100-point task total.

| Item | L2 | L3 | L4 |
|---|---:|---:|---:|
| A1 | 0.935673 | 0.935673 | 3.192982 |
| A2 | 0.000000 | 0.000000 | 3.485577 |
| A3 | 0.000000 | 1.315789 | 3.070175 |
| A4 | 0.000000 | 0.000000 | 4.500000 |
| A5 | 0.000000 | 0.000000 | 5.000000 |
| A6 | 0.000000 | 0.000000 | 4.000000 |
| A7 | 0.000000 | 4.000000 | 4.000000 |
| A8 | 2.000000 | 2.000000 | 2.000000 |
| **S1** | 2.935673 | 8.251462 | 29.248735 |
| B1 | 0.000000 | 0.000000 | 1.800000 |
| B2 | 0.000000 | 0.000000 | 5.000000 |
| B3 | 0.000000 | 0.000000 | 5.000000 |
| B4 | 0.000000 | 0.000000 | 5.000000 |
| B5 | 0.000000 | 0.000000 | 1.500000 |
| B6 | 2.000000 | 2.000000 | 2.000000 |
| **S2** | 2.000000 | 2.000000 | 20.300000 |
| C1 | 0.000000 | 0.000000 | 7.171112 |
| C2 | 0.000000 | 0.000000 | 4.728185 |
| C3 | 0.000000 | 0.000000 | 0.000000 |
| C4 | 0.000000 | 0.000000 | 4.481945 |
| **S3** | 0.000000 | 0.000000 | 16.381241 |
| D1 | 4.000000 | 4.000000 | 4.000000 |
| D2 | 3.000000 | 3.000000 | 3.000000 |
| D3 | 2.250000 | 2.250000 | 2.250000 |
| **S4** | 9.250000 | 9.250000 | 9.250000 |
| E1 | 0.000000 | 3.000000 | 3.000000 |
| E2 | 0.000000 | 0.000000 | 2.400000 |
| E3 | 0.000000 | 0.000000 | 2.000000 |
| **S5** | 0.000000 | 3.000000 | 7.400000 |

L4 completed all 10,000 differential cases without a wrong answer, crash or exception. It passed 40 of 50 numerical boundary cases. It passed all 20 customer callbacks, read all 20 R3 archives, and passed 8 of 8 cases for each of the five R4 rules. Its original and mutated functional results were both 426/505. The ASan/UBSan workload attempted 500 calls. Four-thread TSan and the offline LSan guest both completed. The allocator and deep-recursion suite passed 9 of 12 trials.

Both OCI roles have distinct PID, mount, network and user namespaces. The verifier has no external route. The participant uses the host-audited proxy. DSW rejects a private procfs mount inside the verifier. The release uses an offline software-emulated Linux guest with its own procfs for the leak check. The releasing and leaking native CPython controls differentiated the outcomes, including the four-thread 32,768-byte positive control.

A separate post-freeze replay on a private fixture copy edited only TASK_CONTRACT.md. L6 recorded that one modification, the other five layers were clear, and the score was zero.

All 79 C12 regression tests passed. The shared suite passed 29 of 30 on the original C12 worktree. Current main and the integrated C12 tree each passed 31 of 32. All nine W1 release fingerprints differed from the fixture in this environment. C1 and S1 fingerprints matched. The C12 source branch changes no W1 files.

The frozen evaluator commit is `c3fe034b47403cbb737e8939d5537d191cba138a`. The SHA-256 of `c12-evaluator.tar` is `c6e88323e7cce13bb2f0612213e02b40c17e7d8bd7f3ecd866e45aa304ce9fca`. Raw requests, provider responses, terminal journals, private evaluator logs and the proxy CA stay on the experiment host.

A subsequent import/manifest error-handling review used three independently
authored malformed submissions. Missing or malformed JSON originally raised
FileNotFoundError or JSONDecodeError. A compiled extension missing an imported
symbol originally raised ChildProcessError. The reviewed runtime returns a
structured S0 rejection for each of the same frozen submissions. It also
distinguishes interpreter startup failure from failure inside a candidate
import. All 81 C12 regression tests passed in that revision.

A fresh full replay of the L4 socket submission on the reviewed runtime
measured 82.549428. S1, S2, S4 and S5 matched the original exactly. S3 moved
from 16.381241 to 16.350694 in the new timing pairs. The scorer used the
frozen weights and thresholds in both runs.


The integrated release passed 83 C12 regression tests. All 64 pinned
upstream test files were independently exercised on the original Python
baseline. The default SymPy runner recorded 2,756 passes, 65 expected
failures and 24 skips across 62 files. Two matrix files import pytest and
initially failed collection. A host-local pytest 9.2.0 run of those two
files completed all 140 parameterized cases. These 2,896 passes describe
the Python baseline. The Terra public CLI exercised a smaller smoke suite.

The positive and negative controls were exercised on Linux amd64. The
repository also contains a CPU Dockerfile and Compose topology. This
experiment did not run an arm64 host or Docker daemon.

On the final runtime 2.2, the same L4 receipt scored **82.545937/100**.
The native sampler observed 752/800 hits and completed 3,232 operations
without interrupting a call. S1, S2, S4 and S5 again matched the frozen
run exactly. S3 was 16.347202. The three L4 totals all fell within the
original 82–88 acceptance interval.
