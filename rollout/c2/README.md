# C2 · 客户身份迁移轨迹

同一份中文题面，固定业务实例 17217/A。完整场保留十轮交互、工具证据、工位快照、订阅端回执、原评分及校验和。`final-grade.json` 是用最终版检查点对同一作答的离线复评；`grade.json` 保留该场的原始评分。

| 模型与 Harness | 轨迹 | 完成 | 原评分 | 最终评分 |
|---|---|---:|---:|---:|
| DeepSeek 4.1 Flash + Claude Code | [首场](deepseek-v4.1-flash/cohorts-17217-A/) | 10/10 | 93.60 | 95.60 |
| DeepSeek 4.1 Flash + Claude Code | [独立复测](deepseek-v4.1-flash/cohorts-17217-A-repeat-2/) | 10/10 | 94.70 | 96.00 |
| GPT-6.1-Terra + Codex | [完整场](gpt-6.1-terra/17217-A/) | 10/10 | 100.00 | 100.00 |
| Qwen 3.8 Flash + Claude Code | [按用户要求停止](qwen3.8-flash/17217-A/) | 6/10，第七轮中断 | — | — |

两场 DeepSeek 的原评分为 atoms-1。Terra 原评分为 atoms-2；千问使用同一材料及 atoms-2 协议启动，其停止记录和在途工具轨迹已保留。公开包省略凭据、供应商推理正文和账户遥测。[题目与复评命令](../../tasks/c2/) · [评分审计](../../docs/results/c2/)
