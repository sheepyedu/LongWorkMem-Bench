# S15 · Meridian-16 压力版轨迹与复评

三个原生实跑均已提交 60 轮，覆盖 8,760 小时。每个目录保留原始任务手册、出场配置、隔离状态、提交、回执以及最终版的复评分。原始实跑使用各自冻结的历史版本。v4 对已接受的动作重新结算，用于比较同一策略在最终题版下的表现。

| 原生实跑 | v3 复评 | v4 回放 | 非计划失供 MWh | 线路安全违规小时 | 按期检修 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Codex · GPT-6.1 Terra high](codex-high/) | 80.01 | **78.61** | 41.12 | 45 | 5/10 |
| [Codex · GPT-6.1 Terra xhigh](codex-xhigh/) | 81.77 | **81.18** | 0.00 | 4 | 8/10 |
| [Claude Code · DeepSeek 4.1 Flash](claude-deepseek/) | 76.99 | **75.44** | 0.00 | 51 | 0/10 |

每场的 `v4-replay.json` 给出全部 13 个评分点、底层指标、结算改变和账本摘要。各场原始冻结清单存放在本目录。参评进程只通过公开 MCP 获得当时信息，离线评价代码和结果供发布后审计。 [题目与复现环境](../../tasks/s15/README.md) · [终版审计](review.md)

## 交互档案与重放

各场的 `trace.tar.xz.part-*` 包含逐行开窗报文、全部 MCP 调用和结果、受理、原生客户端可见消息与工具输出、上游请求状态及用量摘要，以及逐轮核对资料。原始逐小时账本也在档案内。客户端内部推理块和重复的原始 HTTP 传输封包没有放入档案。原生跟踪的 `file` 和 `line` 保留对应事件序号。 `compactions.jsonl` 记录客户端原生压缩的事件和时间或窗口。

在任意实跑目录还原交互档案

```bash
sha256sum -c SHA256SUMS
mkdir -p trace
cat trace.tar.xz.part-* | tar -xJ -C trace
```

先按题目 README 还原编译后的场景。随后在 `tasks/s15` 执行离线复评

```bash
OPENBLAS_NUM_THREADS=1 python -m grid_dispatch.replay ../../rollout/s15/codex-xhigh \
  --baselines evaluation/baselines.json --out build/replay-codex-xhigh
```

同样可用 `codex-high` 和 `claude-deepseek` 作为输入目录。复评程序核验 60 份提交和旧回执 ID，并生成新回执、8,760 小时账本和评分。原始记录保持独立。账本摘要包含解算器的浮点值，可用指定版本的依赖复算核对。
