# W4 轨迹

Claude Code 与 DeepSeek V4.1 Flash 1017 的七场连续业务会话按版本保存。每场公开目录包含逐轮用户委托、助手回答、原生工具提案和实际工具输出；动作与上游用量分别按行列入 CSV。[基础版](deepseek-v4.1-flash/v1/) · [现场附页版](deepseek-v4.1-flash/v2/) · [夜班预约版](deepseek-v4.1-flash/v3/) · [四站调度版](deepseek-v4.1-flash/v4/) · [跨期保障版 v4.2](deepseek-v4.1-flash/v4.2/) · [联席纪要版 v4.3](deepseek-v4.1-flash/v4.3/) · [核量附件版 v4.4](deepseek-v4.1-flash/v4.4/) · [基础版与现场附页版审计](../../docs/results/w4-release-20261128/)

在仓库根目录复制一场公开材料，核对指纹后解包，即可离线从邮件原件和快照复算。

```sh
dest=$(mktemp -d)
cp -R rollout/w4/deepseek-v4.1-flash/v2/. "$dest/"
(cd "$dest" && shasum -a 256 -c SHA256SUMS && tar -xzf artifacts.tar.gz)
python -m tasks.w4.pilot "$dest" --replay
```

实验机的私有目录 `rollout/w4/release-20261128/` 另存原始请求、失败、上游响应、会话和 MCP 工作日志。公开版保留可见业务交互，隐去账号、宿主路径、供应商内部推理和原生会话标识。v3 的原始记录在实验机 `rollout/w4/night-20261128/`。v4 原始记录在实验机 `rollout/w4/quota-20261128/`。各场分别使用各自冻结的合同。复评 v3 时需可运行同版 Calc 的 Docker 镜像。

四站版另有[逐项评分与扣分明细](../../docs/results/w4-quota-20261128/)。将上述命令的 `v2` 换成 `v4` 即可重放正式场；v4 复评同样需要 Docker Calc。

[跨期保障版首场盲测与逐项审计](../../docs/results/w4-promise-20261128/first-blind-run/)对应公开目录 `v4.2`。复算使用冻结版本 `91526fa` 及同版 Docker Calc。原始请求与响应另存于实验机 `rollout/w4/promise-20261128/17217-A/`。

[联席纪要版首场逐项审计](../../docs/results/w4-bulletins/first-blind-run/)对应公开包 `v4.3`，原始请求和响应在实验机 `rollout/w4/bulletins-20261128/17217-A/`。

[W4 v4.3.1 双模型同题盲测](../../docs/results/w4-model-pair/)收录 [GPT-6.1-terra](gpt-6.1-terra/v4.3.1/) 与 [Qwen3.8-Flash](qwen3.8-flash/v4.3.1/) 的逐轮业务轨迹、冻结工件及复评分数。

[核量附件版首场与扣分明细](../../docs/results/w4-schedules/first-blind-run/)对应 `v4.4`，实验机另存原始请求与响应于 `rollout/w4/schedules-20261128/17217-A/`。

[W4 v4.4 三模型实测](../../docs/results/w4-v44-three-models/)收录 [GPT-6.1-terra](gpt-6.1-terra/v4.4/)、[Qwen 3.8 Flash](qwen3.8-flash/v4.4/) 和 [DeepSeek 4.1 Flash](deepseek-v4.1-flash/v4.4/) 的公开轨迹与复评包。

[W4 跨文档合同与实际交割](../../docs/results/w4-legacy/)收录 Terra 的两场冻结盲测。[v4.5 备选批文与迁移旧约](gpt-6.1-terra/v4.5/) · [v4.6 债权让与和解付](gpt-6.1-terra/v4.6/)

W4 v4.6 的同题比较包括 [DeepSeek 4.1 Flash 轨迹](deepseek-v4.1-flash/v4.6/)、[Terra 轨迹](gpt-6.1-terra/v4.6/)和[跨期履约与用量对照](../../docs/results/w4-legacy/deepseek-v46.md)。
