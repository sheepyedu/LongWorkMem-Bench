# C4 · Crossport

Two port accounts receive the same rolling booking sheet and weather instruction. Each has its own signed credits, earlier nominations, cash and custody history. A participant maintains one browser dispatcher across nine releases. The dispatcher must decide when to retain a commitment, when to reschedule, and how to reconcile the voyages and balances behind earlier books.

| Release | R1 | R2 | R3 | R4 | R5 | R6 | R7 | R8 | R9 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Bookings in the rolling plan | 112 | 176 | 192 | 240 | 288 | 336 | 384 | 432 | 496 |

The sheets cover 1,088 distinct bookings and 2,656 booking appearances. Each frozen program serves both accounts under four forecasts. The nine releases produce 72 main sailing publications. The historical commissions test two additional pairs of port decisions. [Business rules and settlement](v55/README.md) · [Nine-round trial and frozen submissions](../../rollout/c4/README.md)

## Run the enrolled task

Use Python 3.12 and a Linux/amd64 Docker engine with a host directory that it can bind mount. Run these commands from the repository root. Image restoration uses the pinned public Playwright base and the four archived task layers. Allow about 6 GB of temporary disk space.

```sh
python -m tasks.c4.runtime.restore
python -m unittest discover -s tasks/c4/tests -t .
python -m tasks.c4.preflight /shared/c4/preflight --edition 5.5
python -m tasks.c4.v5.reference /shared/c4/reference reference --edition 5.5
python -m tasks.c4.run /shared/c4/deepseek --model deepseek --edition 5.5
python -m tasks.c4.grade /shared/c4/deepseek /shared/c4/review --scoring 5.3
```

The fresh DeepSeek run uses the native Claude Code CLI and an Ark credential on the host. The participant receives a single continuous session, the released tickets, an offline project and writable notes and scratch directories. Start runs and reviews in fresh directories. Serve only the generated desk to the participant. The author checkout contains the grader, reference and trial evidence. The Dockerfile and browser harness are included alongside the pinned image restoration entry point. [Fresh-run controls](v55/README.md) · [Replay a published run without model credentials](../../rollout/c4/README.md)

The public project includes the MIT-licensed PuzzleScript workshop and Apache-2.0-licensed Piskel sprite editor. Their original licenses ship with the offline assets. Modules under v5 through v541 provide the registered input templates, port simulation and evaluation code used by v55. [PuzzleScript source](https://github.com/increpare/PuzzleScript/tree/e5a9c5a2ece44c2fce3a838414bb2a9a5554db5e/src) · [Piskel source](https://github.com/piskelapp/piskel/tree/5f3f9f9228472609d7748e36efb988c30b0caa8c)
