# LongWorkMem-Bench

LongWorkMem-Bench evaluates whether agents carry decisions, constraints and unfinished work across a long session. Each task advances one business day, shift or turn at a time. The host scores the files delivered at each deadline, the transactions actually accepted and the state left for the next shift.

| Domain | Task | What the agent must carry forward |
|---|---|---|
| Work | [W1 · Procurement close and payroll](tasks/w1/) | Preserve the June close, reconcile later corrections and apply dated approvals to payroll, mail and reserves across nine shifts. |
| Work | [W2 · East Quay tender and performance clearing](tasks/w2/) | Reconcile a tender, settle California equipment taxes and collateral across 36 deliveries, and recover actual misdirected payments. [W2 results](docs/results/w2/performance/) |
| Work | [W4 · Four-station service commitments](tasks/w4/) | Reconstruct historical entitlements from contracts and execute dispatch and settlement at the correct counters over twelve days. |
| Work | [W5 · Subscription migration and restatement](tasks/w5/) | Reconstruct twelve shifts of group filings, settle bank-dependent rights, repair private dispatches and hand over a reactive consolidation model. |
| Work | [W6 · Industrial group close](tasks/w6/) | Reconcile manufacturing invoices, actual cashier transfers, federal and state tax, consolidated EPS and historical shareholder disclosures across twelve deadlines. |
| Code | [C1 · Ticket-hour settlement](tasks/c1/) | Maintain one settlement program across seven shifts and two handovers. Reconcile late events while preserving earlier signed results. |
| Code | [C2 · Customer identity migration and delivery recovery](tasks/c2/) | Preserve booking identity through a cutover, apply a partial withdrawal and resume notification delivery across ten shifts. |
| Code | [C3 · Wind forecast operations desk](tasks/c3/) | Extend a scikit-learn forecasting service while preserving client contracts, dated routing policy and two accepted model releases over ten shifts. |
| Code | [C4 · Tideport Arcade](tasks/c4/) | Ship a cargo game and a graphical dispatch atlas across nine releases, including responsive data visualization, concurrent publication and historical recovery. |
| Code | [C5 · Nightline timetable desk](tasks/c5/) | Maintain nighttime departures and directional transfers across eight shifts, then serve current and historical versions through the same client. |
| Simulation | [S1 · District equipment league](tasks/s1/) | Track ten districts over eighty turns. A new session takes over at turn 41 with the agent's written handover. |
| Simulation | [S4 · Capital project at a Catan table](tasks/s4/) | Honor an amended order, maintain reserves and build during the authorized window across forty turns. |
| Simulation | [S5 · Guandan partnership league](tasks/s5/) | Play 24 regular deals and 14 independent review endings with a fixed partner and evolving opponents. |
| Simulation | [S6 · Joker Club Cup](tasks/s6/) | Manage leases, changing venues and rival bids across 100 windows. Prepare for twelve rising championship blinds, register hand restrictions and commit supplies before each deal. |
| Simulation | [S7 · Martinaise investigation](tasks/s7/) | Reopen twelve disputes across six district intakes, retain evidence through sealed transfers and file two cross-case findings. The original casebook remains replayable. |
| Simulation | [S8 · Tidal Atlas](tasks/s8/) | Survey 126 named sites over 66 watches and deliver on remembered hydrographic evidence. Two histories share a byte-identical final dispatch panel. |
| 游戏 | [G1 · 植物大战僵尸专题](tasks/g1/) | 以《植物大战僵尸》为原型，按难度和阶段制作植物防线、修复缺陷、兼容旧存档。 |
| 3D | [D1 · 单猫制作](tasks/d1/) | 完成可编辑建模、材质、绑定、渲染和 GLB 交付。 [首批 3D 题库](tasks/d1/questions/) |
| 3D | [D2 · 猫咖展陈](tasks/d2/) | 只改授权猫，保留其余展品与签收版场景。 |

All published tasks use English participant instructions, materials and tools.

## Run a task

Use Python 3.12 and Docker. Start from the task README above for the image, dependencies, supported harnesses and launch command. W1 also uses LibreOffice Calc. Keep provider credentials on the host. The public configuration has no model-request cap.

Each rollout has its own directory. The index links to completed English runs, their scores and replay instructions. [Rollouts](rollout/) · [Public protocol](docs/protocol.md)

## Fixed-instance variance batch

The English batch alternates W1, W4, C1, C2, S1 and S4 in eight worker slots. It runs each task sixteen times with fresh workspaces and sessions, for 96 jobs. The runners retain the task's published seed, tools, scoring and usual endpoint settings. The Qwen server must advertise `qwen38-flash-next-fp8` at `http://127.0.0.1:19148/v1`. This batch uses its direct response mode.

Install both `tasks/w1/requirements.txt` and `tasks/c2/requirements.txt`. Prepare the Docker images listed in the six task READMEs and make the batch and temporary directories writable by the Docker host. W1 needs Calc on the host, or a sandboxed Calc wrapper set in `W1_SOFFICE`. Then run:

```sh
scripts/variance_launch.sh /path/to/shared/en-qwen-batch
python -m scripts.variance_batch status /path/to/shared/en-qwen-batch
```

Each numbered workspace retains its own trace and grade. The status file reports scored, failed, interrupted, running and queued jobs. Dispersion includes the sample variance and standard deviation, plus distances from the mean to the observed minimum and maximum. Only valid scores enter these statistics. The setup recovery command `python -m scripts.variance_batch run BATCH --retry-setup-failures` waits for the batch lock, preserves the original artifacts and runs only failed slots with no provider request record.

On PAI DockerBoard, `scripts/variance_docker.py` can be installed as `docker` on the runner's PATH next to a `docker-board` link to the actual CLI. Set `DOCKER_HOST` to the managed socket. The wrapper applies the requested capability drop and no-new-privileges at exec time for daemons that reject those two command-line options. Verify isolation before starting the batch. [H20 Benchmark dashboard](https://clm-rl-observatory.agile-rook-4727.chatgpt.site/benchmark)

The batch's [open maintenance items and diagnostic excerpts](docs/results/qwen-flash-variance-20261129/) document scorer compatibility, sandbox setup and monitoring issues.

## 游戏与 3D 评测

三个题包共用工单下发、快照封存、复评和审计入口。镜像、工具和评分见各题说明。运行目录、原始证据、缓存和模型权重放在 `../data`。

`game-3d` 批次对 G1 长程题、D1 `c01` 和 D2 各跑 16 次 A 版。先准备镜像，再用 `LWM_CREATION_MODEL` 指定模型。通过 `LWM_CREATION_HARNESS` 选择 `dsh`（默认）、`codex` 或 `claude-code`。自定义 DSH 路由通过 `LWM_CREATION_PROVIDER` 指定服务商，`LWM_CREATION_PROVIDERS` 指向宿主配置文件。

```sh
python -m scripts.variance_batch run ../data/game-3d/variance --suite game-3d
python -m scripts.variance_batch status ../data/game-3d/variance --suite game-3d
python -m tasks.creation.paired --help
```

两长两短对照将 A/B 各跑一次全程和一次单轮改稿，记录 W08 工单哈希、改稿与保护项得分，以及每版的短场减长场分差。

## Design new tasks

Freeze evidence at the deadline and verify that an early decision changes a later business outcome. Report task scores alongside input, cached input, output and observed context compactions. A single successful run cannot establish stability or distinguish task skill from memory management. [Task catalogue](docs/design/session-candidates.md) · [Work task design](docs/work-task-design.md) · [Work authoring skill](.agent/skills/work-bench/SKILL.md) · [Code authoring skill](.agent/skills/code-bench/SKILL.md) · [Simulation authoring skill](.agent/skills/situation-bench/SKILL.md)
