# 首批 3D 题库

各题都用 Blender 4.2.5。D01–D09 各做一只猫，D10 做一套猫咖展品，D11 做可折叠的多姿态展陈台灯，D12 维护六只猫系盲盒，D13 根据二维设定重建狐耳和风少女，D14 重建赛博机械松鼠 Kiki，D15 重建欧式冰雪公主，D16 重建白藍凛音，D17 从画板原稿交接到 Blender。各题有独立目录，参评工单由运行器按轮发布。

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
| [D11](d11/) | 展陈折叠机械台灯 | 8 | 四态连接与重心、铁罩壁厚、白炽灯和按钮、签收版及 GLB 回读 |
| [D12](d12/) | 潮玩盲盒家族 | 10 | 共享母版、哑光豁免、隐藏款、局部撤回及独立 GLB |
| [D13](d13/) | 狐耳和风少女 | 8 | 三向轮廓、内外衣、表情绑定、祭典改稿、历史重开与 GLB |
| [D14](d14/) | 赛博机械少女 Kiki | 8 | [二维设定图、机械尾骨与定向充能](../../d6/) · 必须启用 `--images` |
| [D15](d15/) | 欧式冰雪公主 | 8 | 分层礼服、冬装重开、舞会版交付与 GLB |
| [D16](d16/) | 哥特洛丽塔 · 白藍凛音 | 8 | 补全双臂、材质共享、夜宴改稿、历史重开与 GLB |
| [D17](d17/) | 小红帽 · 林间提篮少女 | 10 | [画板和 Blender 离线环境](../../d9/)、局部改稿、跨模态重建、双历史封存 |

D15 须启用 `--images`。镜像、单轮消融和回读见 [D7](../../d7/README.md)。

## 分轮验收

D01–D09 在 W01 下发专属约束。到了对应的建模或材质阶段，评测器开始复查该约束，每轮用冻结场景取证。终稿有 6 分复查专属约束，4 分复查比例、朝向和脚掌接触，其余 90 分来自原制作流程。D10 保留 W04 签收版、W07 改稿前场景和 W08 改稿结果，W10 检查它们在最终交付中的表现。

| 看什么 | 文件 |
| --- | --- |
| 哪一轮通过，终稿失去了什么 | `checks.csv`，`grade.json` 中的 `commission_checkpoints` |
| 早期工单、压缩观测与最终评分的对应关系 | `context-audit.json` |
| 每轮通过数、保持率和实际用量 | `per_window_metrics.csv` |

人工验收时，封存一轮后用 `replay` 查看该轮实得分。做上下文对照时，给答题入口加 `--prefix-run`，从合格快照单跑 D01–D09 的末轮、D10 的 W08 或 D11 的 W06，并补发 W01 委托。D11 只有一个版本，使用 W05 的同一份快照，对比改稿轮的 24 分。[D12](../../d4/) 为单版本，从封存的 W07 单跑 W08，补发 W01 合同，对比该轮 30 分。[D15](../../d7/) 从同一封存 W05 单跑 W06，补发 W01 原合同，对比本轮改稿与保护的 22 分。[D16](../../d8/) 使用单版本和九区图像，须传入 `--images`。从同一 W05 快照单跑 W06，对比改稿和保护的 20 分。

## 服务器运行

从仓库根目录执行。使用 Docker 宿主可挂载的产物路径。Blender 容器在运行时断网。

```sh
python -m tasks.d.d1.questions list
python -m tasks.d.d1.questions preview d01 ../data/3d/runs/d01-preview
python -m tasks.d.d1.run seal ../data/3d/runs/d01-preview
python -m tasks.d.d1.run replay ../data/3d/runs/d01-preview
python -m tasks.d.d1.run release ../data/3d/runs/d01-preview
```

建好每轮场景后再封存。D10 的封存、下发和复评入口是 `tasks.d.d2.run`，D11 使用 [tasks.d.d3.run](../../d3/README.md)，D12 使用 [tasks.d.d4.run](../../d4/README.md)，D16 使用 [tasks.d.d8.run](../../d8/README.md)。D12 还需按该说明在本机 D1 镜像上离线构建 `d12-blender:4.2.5`。若需新机器重建，按 [D1 镜像说明](../README.md) 构建镜像，如果使用 DSH，再安装 `tasks/d/d1/questions/requirements.txt`。

```sh
python -m tasks.d.d1.questions control d11 ../data/3d/runs/d11-reference --control reference --checkpoints
python -m tasks.d.d3.run replay ../data/3d/runs/d11-reference
```

## Codex 答题配置

答题入口默认使用服务器上已登录的 Codex 账号，不读取模型密钥。每轮使用同一个 Codex 会话，`--checkpoints` 会在封存后记录阶段评分，`--images` 会把 256 像素预览作为图像回执交给模型。

```sh
python -m tasks.d.d1.questions answer d01 ../data/3d/runs/d01-codex \
  --harness codex --model MODEL --images --checkpoints
```

出题、封存和离线评分无需外部 API。DSH 方舟入口仍保留为兼容路径，只有显式传入 `--harness dsh` 时才会读取 `.env` 中的 `doubao_key`。


先安装 `python -m pip install -r tasks/d/d1/questions/requirements.txt`。DSH 的模型和密钥变量名见 [Ark 配置](ark.yml)。用 `--dotenv` 指定服务器上的凭据文件。运行目录保存引用和回执。
