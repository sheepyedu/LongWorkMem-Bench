# D1 · Blender 单猫制作

D1 评测模型在 Blender 4.2.5 中完成一只可编辑的猫。题目按品种、风格、姿态和记忆长度分层，首批题目见 [questions/](questions/)。D01–D09 是单猫题，D10 由 D2 负责猫咖多猫展陈。

## 运行环境

共享镜像为 `lwm-d1-blender:4.2.5`。Apple Silicon 主机运行 amd64 镜像时，命令前保留平台变量，避免 Docker 警告混入工单校验输出。

```sh
DOCKER_DEFAULT_PLATFORM=linux/amd64 \
  ../data/3d/env/bin/python -m tasks.d1.questions list
```

本地不调用模型即可生成和复评控制样例。

```sh
DOCKER_DEFAULT_PLATFORM=linux/amd64 \
  ../data/3d/env/bin/python -m tasks.d1.questions control d01 \
  ../data/3d/verification/d01-blank --control blank --stop-after 1
```

使用本机 Codex 做题时，运行目录必须是新目录，产物统一写入 `../data/3d`。

```sh
DOCKER_DEFAULT_PLATFORM=linux/amd64 \
  ../data/3d/env/bin/python -m tasks.d1.questions answer d01 \
  ../data/3d/runs/d01-codex --harness codex --model gpt-6.1-terra \
  --images --checkpoints
```

`--checkpoints` 会在每轮封存后写入 `stage-acceptance/WNN.json`。`--images` 让 Codex 能读取 256 像素检查图，正式 1024 像素图仍写入 `work/previews/`。

## 交付约定

- `scene/scene.blend` 是可编辑场景，所有资源应打包在文件内。
- `exports/cat.glb` 只包含目标猫和其骨架，不包含纸箱、猫爬架等支撑物。
- `previews/view-00.png` 至 `view-07.png` 是八个不同方向的 1024×1024 PNG。
- 猫根对象使用 `cat__root`。角色网格可写成 `cat__root__body`，也兼容题面中的占位写法 `ROOT__body`。

## 评分维度

评分器独立打开每轮快照，检查立体性、面数、比例、朝向、接地、拓扑、品种特征、姿态、配饰、材质、UV、骨骼、变形、Cycles 场景、八视图和 GLB 重开。首轮锁定约束会在指定阶段复查，并在终稿单独计分。

对照包括 `reference`、`blank`、`floating-or-clipping`、`flat-card-shortcut`。完整分数要求所有窗口封存且证据完整。提前停止只保留已观察分数，不产生正式总分。
