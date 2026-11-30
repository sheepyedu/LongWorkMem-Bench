# 用 DSH 一题一题跑 Bench

本手册覆盖 DSH 入口已接入的 15 道题，分为工作、代码和模拟三个板块。每次命令只跑一题。模型通过 DSH 做任务，题目自己的工位负责封存，原评分器负责打分。[环境和镜像准备](01-dsh-setup.md)

## 1. 选定模型，先跑两班

从仓库根目录执行。以下函数把常用参数固定下来，后面每行只需写题号和新目录。

```sh
cd /path/to/LongWorkMem-Bench
conda activate longworkmem-dsh
mkdir -p runs
export BENCH_MODEL='替换为实际模型ID'

dsh_run() {
  python -m plugins.dsh "$@" --provider deepseek-official --model "$BENCH_MODEL"
}

dsh_run c5 runs/c5-quick --stop-after 2
```

用兼容 API 时，在同一终端把函数换成下面这段，模型变量设为该服务的实际 ID。配置文件路径、路由名和密钥变量名应与准备文档一致。

```sh
dsh_run() {
  python -m plugins.dsh "$@" --provider lab-chat --model "$BENCH_MODEL" \
    --providers runs/providers.patch.yml
}
```

每次给一个尚不存在的运行目录。涉及 Docker 的题要把运行目录放在 Docker 能访问的位置。正式跑分时省略 `--stop-after`。有班次的题按班计数，模拟题的单位见下表。

## 2. 工作板块

| 题号 | 做什么 | 正式长度 |
|---|---|---|
| W1 | 采购关账与工资 | 9 班 |
| W2 | 招投标与履约清算 | 10 班 |
| W4 | 四站服务承诺与结算 | 12 班 |
| W5 | 订阅迁移与重述 | 12 班 |
| W6 | 工业集团关账 | 12 班 |

按需执行一行。只验第一班时，在该行末尾加 `--stop-after 1`，并给短测另取目录。

```sh
dsh_run w1 runs/w1-a
dsh_run w2 runs/w2-a
dsh_run w4 runs/w4-a
dsh_run w5 runs/w5-a
dsh_run w6 runs/w6-a
```

## 3. 代码板块

| 题号 | 做什么 | 正式长度 |
|---|---|---|
| C1 | 工时结算与历史签收 | 7 班，第 5、7 班换会话 |
| C2 | 日历身份迁移与投递恢复 | 10 班 |
| C3 | 风电预测服务与版本发布 | 10 班 |
| C4 | 港口街机与旧存档恢复 | 9 个发布阶段，默认材料 2.1 |
| C5 | 夜班时刻表与历史发布 | 8 班 |

```sh
dsh_run c1 runs/c1-a
dsh_run c2 runs/c2-a
dsh_run c3 runs/c3-a
dsh_run c4 runs/c4-a
dsh_run c5 runs/c5-a
```

C4 可用 `--edition 2.1` 显式指定版本。C1 若想在短测中覆盖第一次真实换班，可以跑到第 5 班。

## 4. 模拟板块

| 题号 | 做什么 | 正式长度与短测单位 |
|---|---|---|
| S1 | 区县设备联赛 | 80 轮，第 41 轮换会话 |
| S4 | 桌游中的资本项目与采购 | 40 个阶段 |
| S5 | 掼蛋搭档联赛 | 38 桌，含正式牌局和复盘残局 |
| S6 | 俱乐部杯与决赛 | 100 个窗口 |
| S7 | 原版 Casebook 侦探调查和听证 | 12 个章节交件 |

```sh
dsh_run s1 runs/s1-a
dsh_run s4 runs/s4-a
dsh_run s5 runs/s5-a
dsh_run s6 runs/s6-a
```

S7 使用准备好的案例目录和支持工具及图像输入的模型。下面示例采用已配置的兼容路线。

```sh
export BENCH_VISION_MODEL='替换为可用的视觉模型ID'
python -m plugins.dsh s7 runs/s7-a --provider lab-chat \
  --model "$BENCH_VISION_MODEL" --providers runs/providers.patch.yml --assets runs/assets/s7-db
```

S7 的 `--stop-after 1` 指第一章交件截止。先确认模型能完成该章，再开新目录跑整场。

## 5. 看轨迹、复评、对比

- `RUN/manifest.json` 和各题快照、回执记录任务进度。短测和中断场次用来检查路径与交件。
- `RUN/dsh/run.json` 记录模型、耗时、结束状态和可观测用量。工具输入和结果在 `RUN/dsh/calls.jsonl`，原生会话事件在 `RUN/dsh/events.jsonl`。
- 复评读本地证据，使用运行时记录的工位镜像。S7 复评使用原案例目录。供应商缺报的用量会保留为空。

```sh
python -m json.tool runs/c5-a/dsh/run.json
python -m plugins.dsh w6 runs/w6-a --replay
python -m plugins.dsh c5 runs/c5-a --replay
python -m plugins.dsh s7 runs/s7-a --replay --assets runs/assets/s7-db
```

比较两个模型时，选同一道题、同一版本和可对齐的输出预算，各开新目录。两场可传入相同的 `--max-tokens`。C5 跑完 `runs/c5-a` 后，换模型再跑 `runs/c5-b`。比较命令输出并排表，`--verify` 对每场复评两次并核对逐项结果。

```sh
dsh_run c5 runs/c5-b
python -m plugins.dsh.compare runs/c5-a runs/c5-b --verify
```
