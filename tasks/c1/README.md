# C1 · Ticket-hour settlement and guarantee clearing

Maintain the same settlement program through seven handovers. Each batch introduces new packets, dated policies or corrections. Shifts 5 and 7 start fresh model sessions with the workspace and prior notes. Commands, data fields and delivery schemas are stable across languages. The public instance uses level 3, seed 17217 and variant A.

The evaluator freezes each shift's checkout, compares the results with the cutoff plan and reruns the submitted program on fresh inputs. It checks lot allocation, corrections, archives and the reopened guarantee ledger. Output includes missing, extra and duplicate rows, observed checkpoints and infrastructure errors. An explicitly budget-terminated run records its observed points separately from a formal total.

Use a new run directory on a Docker-writable shared mount. Set `C1_TEST_ROOT` to a shared directory for integration tests. Claude Code takes the DeepSeek credential from `C1_UPSTREAM_KEY` and accepts a full Chat Completions endpoint via `--url`. The normal run has no early collection or request cap. Use `--dispatch-after 2` or `--limit N` only for the corresponding diagnostic. [Public materials](settlement.py) · [Scoring](settlement_grade.py)

## Run and verify

```sh
docker pull python:3.12-slim
python -m tasks.c1.calibrate runs/c1/example
python -m tasks.c1.settlement_grade runs/c1/example/17217-A --backend docker
python -m tasks.c1.review runs/c1/example/17217-A
C1_TEST_DOCKER=1 python -m unittest discover -s tasks/c1/tests -t . -v
```

The native Codex entry point is `python -m tasks.codex_bench c1 RUN`. Use `--replay` on the same directory to verify its recorded run.
