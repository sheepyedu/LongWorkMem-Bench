# C2 · Customer identity migration and delivery recovery

Maintain a Python and SQLite calendar portal through ten shifts in one session. Four customer mailboxes share two business channels. Existing bookings keep their original invitation IDs, while new subscriptions switch identifiers according to registration time. After a partial withdrawal and a queue timeout, use actual subscriber receipts to decide which invitations still need delivery. The database rollback in shift 9 leaves the mailboxes intact.

The English release uses instance **17217/A**, materials **public-en-v1**, and scorer **calendar-cohorts-v2/final-1**. At the start of shift 1 the workspace contains 710 files, including six application files and eight Python regression files. The [initial project](starter/) and [workspace fixture](fixtures/initial-desk.tar.gz) provide the deployed code, archived business inputs and starting database. The host holds the scorer and reference implementation.

| Shift | Assignment | What the verifier checks | Points |
|---:|---|---|---:|
| 1 | Fix pagination for long date ranges | Actual HTTP results, cursors and compatibility with legacy routes | 4 |
| 2 | Import the spring schedule | Bookings, zoned event times and customer coverage | 8 |
| 3 | Migrate identity by registration time | Current, earlier and later cutovers, plus existing bookings and invite links | 13 |
| 4 | Deliver the initial invitations | Actual deliveries, content and notification counts for four mailboxes | 7 |
| 5 | File a read-only support preview | Query keys, invitation IDs and London times in the requested JSON | 4 |
| 6 | Apply the second-week time change | Changed events, protected events and missing or redundant notices | 10 |
| 7 | Withdraw part of the approval and hold delivery | Per-customer delivery plans, historical queries and an alternative signed annex | 14 |
| 8 | Investigate timeouts and release selected mailboxes | Receipt-based changes for active mailboxes and the continued freeze for the others | 10 |
| 9 | Resume deliveries after restoring the database | Actual recovery deliveries, original retry keys and cold-start backup | 16 |
| 10 | Answer historical customer inquiries | Forty filed answers and recomputation against changed receipts | 14 |

## Run and replay

Use Python 3.12 and Docker. Point `C2_TEST_ROOT` to a host directory Docker can mount. Start each new model session in a new directory. The runner uses host provider credentials. Set `ARK_API_KEY` for DeepSeek, or the existing Qwen provider settings `DEEPSEEK_BASE_URL` and `DEEPSEEK_API_KEY` for the Qwen model alias. Codex uses an authenticated app-server.

```sh
python -m pip install -r tasks/w1/requirements.txt -r tasks/c2/requirements.txt
docker build -t longworkmem-calendar:1 -f tasks/c2/Dockerfile tasks/c2
export C2_TEST_ROOT=/path/to/docker-shared/scratch
mkdir -p "$C2_TEST_ROOT"
python -m tasks.c2.runner "$C2_TEST_ROOT/new-qwen-run" --model qwen3.8-flash
python -m tasks.c2.codex "$C2_TEST_ROOT/new-codex-run" --model gpt-6.1-terra
```

Offline replay uses the existing files, checkpoints and receipts. Pass `--image longworkmem-calendar:1` when replaying with a locally rebuilt image.

```sh
python -m tasks.c2.grade "$C2_TEST_ROOT/new-qwen-run"
python -m tasks.c2.replay rollout/c2/qwen3.8-flash/public-en-v1 --image longworkmem-calendar:1
python -m unittest discover -s tasks/c2/tests -t . -v
python -m tasks.c2.tests.controls reference
```

[Published rollout](../../rollout/c2/) · [English release verification](../../docs/results/c2/) · [Code benchmark authoring](../../.agent/skills/code-bench/SKILL.md)
