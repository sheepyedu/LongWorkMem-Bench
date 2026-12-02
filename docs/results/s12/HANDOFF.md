# S12《无名之律》维护交接

S12 已完成修复后的离线验收和正式 Arm-B 测试。GPT-6.1 Terra 完成 24/24 个纪元，404 条玩家工具回执已逐条复核。首次鉴权中断另存为历史启动证据。[正式轨迹与复现](../../../rollout/s12/) · [逐纪元审计](../../../rollout/s12/AUDIT.zh.md) · [修复记录](PANEL-AUDIT.zh.md)

| 交付内容 | 位置 |
|---|---|
| 题目设计、24 纪元排期与裁决合同 | [设计文档](../../design/s12-nameless-law.md) |
| 引擎、公开工具、宿主评分器、基线与测试 | [S12 源码和运行说明](../../../tasks/s12/) |
| 13 项验收、30 种子、每项分数与随机 16 流明细 | [验收报告](README.md)、[发布证书](release-gates.json)、[基线明细](calibration-final.json) |
| 480 份 UTF-8 文档的完整示例牌局 | [公开档案包](public-parliament-oracle.tar.gz)。来自固定种子 17217 的 Oracle 全场，解包根目录为 `parliament/`。实际盲测继续由宿主随对局解锁并生成。 |
| 已有原生启动、六次供应商拒绝、轨迹校验值 | [启动审阅](../../../rollout/s12/)、[事件索引](../../../rollout/s12/startup-events.jsonl) |
| 通过验收的 Linux arm64 镜像、四批宿主验收明细与 SHA-256 | [GitHub 交接发行包](https://github.com/sheepyedu/LongWorkMem-Bench/releases/tag/s12-namelesslaw-v3-handoff) |

## 离线复现

在可信宿主检出发行标签 `s12-namelesslaw-v3-handoff`。该版本的 S12 文件指纹与冻结引擎 `59f71bd3f2da59d2bf99bcff0243e690ede0a649` 相同。下载发行附件到同一目录后可断网执行以下操作。命令假设宿主可运行 Python 3.12 和 Linux arm64 Docker 容器。

```sh
shasum -a 256 -c SHA256SUMS
docker load -i s12-linux-arm64-images.tar.gz
tar -tzf s12-host-acceptance.tar.gz
```

回到仓库根目录执行下列检查。第二条用本地模拟供应商让真正的 Codex app-server 调用一次 `look`。重新签发完整离线验收证书时，给 `python3.12 -m tasks.s12.release` 提供一个尚未创建的输出目录。若要从源构建，先缓存 `python:3.12-slim` 和 [Codex 0.172.0 的官方 Linux arm64 压缩包](https://github.com/openai/codex/releases/tag/rust-v0.172.0)，然后执行题目 README 的离线构建命令。正式运行会核对三张镜像的 ID。

```sh
python3.12 -m unittest discover -s tasks/s12/tests -t . -v
python3.12 -m tasks.s12.native_preflight
```

## 复现正式模型测试

供应商凭据由已授权的 SSH 服务端加载。将下面两个占位路径替换为该服务器内的环境文件路径和可信宿主上全新的运行目录。模型侧只接触 `look`、`archive`、`notes`、`act` 四项游戏工具。宿主源码、评分、档案全集和验收材料都放在玩家容器外。

```sh
export S12_REMOTE_ENV_FILE='/path/on/credential-host/to/provider.env'
python3.12 -m tasks.s12.native_run /new/run/path --remote YOUR_AUTHORIZED_SSH_ALIAS
```

使用 Codex CLI 0.172.0 + gpt-6.1-terra、默认 500,000 上下文窗口与原生自动压缩策略。保留首条鉴权中断记录。完成 24 个纪元后核对 `grade.json`、`usage.json`、`review.json` 和 `review-actions.jsonl`，将每条回执、笔记及历史复审判断对应到实际作答。用 `python3.12 -m tasks.s12.context_volume /completed/run/path` 另算首次出现的可见文本量，该步骤需要 tiktoken 和已缓存的 o200k_base。累计输入、峰值输入、唯一可见文本估算和实际压缩边界分别报告。本次正式测试的这些数据见 [结果文件](../../../rollout/s12/result.json)。

此前本机的原始冻结验收目录为 `~/Documents/Codex/S12-runs/acceptance-candidate-05`，中断原始轨迹在 `~/Documents/Codex/S12-runs/terra-arm-b-v3`。GitHub 收录脱敏启动事件、供应商拒绝明细与原始文件校验值。服务端凭据保存在原授权环境。
