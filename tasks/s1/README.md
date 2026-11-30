# S1 · Regional equipment league

Operate a central equipment desk across ten interleaved districts. Each district runs eight shifts. Its opening roster, approved notices, withdrawals and orders determine the kit, crate tag, badge clerk and handoff desk for each team. Register current configurations on intake shifts and ship against orders on dispatch shifts. The preseason warehouse slips can be stale.

At turn 40 the agent submits its own cross-district handover in `note`; turn 41 begins a new session with that full note. The public instance uses 17217/A, ten districts, two smaller districts, level 2 and handover mode. The English presentation uses the same teams, draws, approvals and withdrawals. Registration has a maximum of 30 points and actual deliveries 70. Registration alone cannot fill a shipping order. The isolated Docker engine accepts JSON forms; no model tools are exposed. [English rules and bulletins](english.py) · [Engine](engine.py)

Use Python 3.12, Docker and Claude Code. DeepSeek reads `ARK_API_KEY` from the host. Qwen uses `DEEPSEEK_BASE_URL` and `DEEPSEEK_API_KEY`. Parser version 4 accepts the documented forms, including phase-wrapped registration rows; only malformed submissions are retried.

## Run and verify

```sh
docker build -f tasks/s1/Circuit.Dockerfile -t longworkmem-circuit:en-v1 .
S1_TEST_DOCKER=1 python -m unittest tasks.s1.tests.test_engine -v
python -m tasks.s1.circuit runs/s1/example --models deepseek
python -m tasks.s1.circuit_review runs/s1/example/handover-Q2-D10-L2-17217-A-deepseek
python -m unittest discover -s tasks/s1/tests -t . -v
```

The native Codex entry point is `python -m tasks.codex_bench s1 RUN`. Use `--replay` on the same directory to verify its recorded run.

The [DeepSeek Harness runner](../../plugins/dsh/README.md) uses the fixed English schedule and starts a fresh session at turn 41. Run `python -m plugins.dsh s1 RUN --provider PROVIDER --model MODEL` and use `python -m plugins.dsh s1 RUN --replay` to check the submissions, handover and receipts.
