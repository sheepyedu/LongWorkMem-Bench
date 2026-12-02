# S12 · The Nameless Law

**GPT-6.1 Terra scored 10.782931/100** in one continuous Codex 0.172.0 Arm-B session, on seed 17217. All 24 sittings closed. Host replay reproduced every one of the 404 game calls and all ten score components. All 404 full returns were found in successful provider requests. Historical appeals were correct on 7 of 18 cases.

| Usage | Observed |
|---|---:|
| Completed provider requests | 429 |
| Input (including cached) | 83,367,102 |
| Cached input | 78,553,693 |
| Output | 23,374 |
| Total | 83,390,476 |
| Peak input for one request | 450,562 |
| Native compactions | 1, in E24 |
| First-seen visible text estimate, o200k_base | 451,397 |

[Full public trajectory](terra-arm-b.tar.gz) · [Score, token and receipt evidence](result.json) · [Per-sitting audit](AUDIT.zh.md) · [Environment and objective-score checks](../../docs/results/s12/PANEL-AUDIT.zh.md)

From the repository root:

```sh
python -m rollout.s12.replay_public rollout/s12/terra-arm-b.tar.gz
```

## Earlier interrupted startup

The first startup stopped at E01 with six HTTP 401 responses before any model output or score. Its original evidence is retained separately. [Attempt ledger](authentication-interruption.json) · [Startup events](startup-events.jsonl)

The revised certification brief is shared by Codex and Claude Code. Run the DeepSeek seat with the same docker context and certified court image. The relay takes a host command that reads a Chat Completions payload on stdin and returns its JSON response.

```sh
python -m tasks.s12.claude /path/to/new-run --provider-command ssh h20-direct /mount-data/Tools/skill-api request --service deepseek --protocol chat --timeout 220
python -m rollout.s12.review_claude /path/to/new-run
```

[DeepSeek 4.1 Flash + Claude Code 正式报告和逐届成绩](DEEPSEEK-AUDIT.zh.md) · [完整玩家轨迹](deepseek-cc.tar.gz) · [早期换届试跑](deepseek-boundary-pilot.tar.gz)
