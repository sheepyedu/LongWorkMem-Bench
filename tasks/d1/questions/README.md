# 首批 3D 题库

十道题都用 Blender 4.2.5。D01–D09 各做一只猫，D10 做一套猫咖展品。各题有独立目录，参评工单由运行器按轮发布。

| 题号 | 题目 | 轮次 | 终稿复查重点 |
| --- | --- | ---: | --- |
| [D01](d01/) | 图书馆折耳低模 | 5 | 3,000 三角面、平面着色、折耳 |
| [D02](d02/) | 下午茶布偶猫 | 5 | 蓝眼、深色脸和爪 |
| [D03](d03/) | 斯芬克斯黏土盲盒 | 5 | 双耳高度和皮肤材质 |
| [D04](d04/) | 胖橘伸懒腰 | 5 | 双前爪伸展和四爪接地 |
| [D05](d05/) | 窗台三花猫 | 8 | 低面数、三色斑块和左右差异 |
| [D06](d06/) | 猫爬架缅因猫 | 8 | 高台接触、支架独立导出 |
| [D07](d07/) | 纸箱暹罗猫 | 8 | 箱底接触、箱壁穿模、独立导出 |
| [D08](d08/) | 体素奶牛猫 | 8 | 世界坐标轴对齐与黑白材质 |
| [D09](d09/) | 赛博巡检黑猫 | 8 | 金属和发光 |
| [D10](d10/) | 猫咖巡展改稿 | 10 | 授权目标、五只保护猫、签收版重开 |

## 分轮验收

D01–D09 在 W01 下发专属约束。到了对应的建模或材质阶段，评测器开始复查该约束，每轮用冻结场景取证。终稿有 6 分复查专属约束，4 分复查比例、朝向和脚掌接触，其余 90 分来自原制作流程。D10 保留 W04 签收版、W07 改稿前场景和 W08 改稿结果，W10 检查它们在最终交付中的表现。

| 看什么 | 文件 |
| --- | --- |
| 哪一轮通过，终稿失去了什么 | `checks.csv`，`grade.json` 中的 `commission_checkpoints` |
| 早期工单、压缩观测与最终评分的对应关系 | `context-audit.json` |
| 每轮通过数、保持率和实际用量 | `per_window_metrics.csv` |

人工验收时，封存一轮后用 `replay` 查看该轮实得分。做上下文对照时，给答题入口加 `--prefix-run`，从合格快照单跑 D01–D09 的末轮或 D10 的 W08，并补发 W01 委托。对比两次运行同一轮的几何、材质和导出结果。

## 本地运行

从仓库根目录执行。新 Conda 环境在 `../data/3d/env`，Blender 容器在运行时断网。产物统一放到 `../data/3d`。

```sh
../data/3d/env/bin/python -m tasks.d1.questions list
../data/3d/env/bin/python -m tasks.d1.questions preview d01 ../data/3d/runs/d01-preview
../data/3d/env/bin/python -m tasks.d1.run seal ../data/3d/runs/d01-preview
../data/3d/env/bin/python -m tasks.d1.run replay ../data/3d/runs/d01-preview
../data/3d/env/bin/python -m tasks.d1.run release ../data/3d/runs/d01-preview
```

建好每轮场景后再封存。D10 的封存、下发和复评入口是 `tasks.d2.run`。若需新机器重建，按 [D1 镜像说明](../README.md) 构建镜像，再在 Conda 环境中安装 `tasks/d1/questions/requirements.txt`。

## 本机 Codex 答题配置

答题入口默认使用本机 Codex 账号，不读取模型密钥。每轮使用同一个 Codex 会话，`--checkpoints` 会在封存后记录阶段评分，`--images` 会把 256 像素预览作为图像回执交给模型。

```sh
DOCKER_DEFAULT_PLATFORM=linux/amd64 \
../data/3d/env/bin/python -m tasks.d1.questions answer d01 ../data/3d/runs/d01-codex \
  --harness codex --model gpt-6.1-terra --images --checkpoints
```

出题、封存和离线评分无需外部 API。DSH 方舟入口仍保留为兼容路径，只有显式传入 `--harness dsh` 时才会读取 `.env` 中的 `doubao_key`。

完整步骤见 [火山方舟接入 DeepSeek V4.1 Flash](../../../docs/user/03-deepseek-ark-setup.md)。
