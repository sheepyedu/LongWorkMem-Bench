# W4 v4.6 正式轨迹

[英文迁移前后对比与离线复评](../../docs/results/english-release/)

| 模型与 Harness | 实例 | 得分 | 公开复评包 |
|---|---|---:|---|
| DeepSeek 4.1 Flash · Claude Code | 17217/A | 60.5099 | [12 轮交互、逐请求用量、冻结产物和逐项评分](deepseek-v4.1-flash/v4.6/) |
| GPT-6.1-terra · Codex | 17217/A | 30.5900 | [12 轮交互、原生用量、冻结产物和逐项评分](gpt-6.1-terra/v4.6/) |

两包均保留两次正式测试时的原件和校验清单。公开部分为脱敏业务轨迹，原始传输另存实验机。复评只需 Python 和同版 Docker Calc。先按[题目说明](../../tasks/w4/)安装依赖并构建镜像。从仓库根目录执行以下示例，将 `bundle` 替换成另一场即可复核。

```sh
bundle=rollout/w4/deepseek-v4.1-flash/v4.6
work=$(mktemp -d)
(cd "$bundle" && shasum -a 256 -c SHA256SUMS)
cp "$bundle/manifest.json" "$work/"
tar -xzf "$bundle/artifacts.tar.gz" -C "$work"
python -m tasks.w4.pilot "$work" --replay > "$work/replayed.json"
python -c 'import json,sys; assert json.load(open(sys.argv[1])) == json.load(open(sys.argv[2]))' "$work/replayed.json" "$bundle/grade.json"
```

复评默认使用 manifest 记录的镜像 ID。其他平台可用相同 Dockerfile 重建后设置 `W4_CALC_IMAGE=longworkmem-release:1`。若跨平台 Calc 的输出不同，保留差异并核对版本。[分项审计与业务解释](../../docs/results/w4/)
