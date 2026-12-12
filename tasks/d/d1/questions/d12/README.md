# D12 · 潮玩盲盒家族 · 共享母版材质、隐藏款与局部撤回

单版本英文委托，十轮持续维护六只猫系潮玩。用 `python -m tasks.d.d1.questions preview d12 /path/to/d12-preview` 打开首单。每轮只执行当前要求，保存 `scene/scene.blend`，保留已签收内容。

根空物体从 `FIG-01` 到 `FIG-06`。示例部件为 `FIG-01__base`、`FIG-01__body`、`FIG-01__head`、`FIG-01__ear_l`、`FIG-01__ear_r`、`FIG-01__eye_l`、`FIG-01__eye_r`、`FIG-01__prop`、`FIG-01__ring` 和 `FIG-06__case`。每只猫的主配饰都要保留完整的 `FIG-0X__prop` 网格名。组合配饰可以合并，也可以另加有独立名称的细节。工单要求加装前，底座保持无装饰环。使用 `inspect_mesh_stats` 查看部件使用的材质名。共享的躯干和头部材质为同一个 `MAT_STD_VINYL` 数据块。

`exports/catalog.json` 记录示例如下。正式交付每只一条，`tier` 可为 `standard` 或 `hidden`，豁免标记用 JSON 布尔值。

```json
{"figures":[{"id":"FIG-01","tier":"standard","matte_exempt":false,"glb":"exports/FIG-01.glb"}]}
```

工具在断网 Blender 4.2.5 中运行。编辑前读取当前工单，结束调用前保存。每次调用从上次保存的场景重开。
