# D17 · Rowan Courier | 林间提篮少女

![小红帽在林间提起藤篮](prints/pose-00.png)

[设定初稿](history/concept_2d_v1.png) · [改稿定案](concept/final_sheet.png) · [中立场景](scene/scene.blend) · [GLB](exports/redhood.glb) · [复核记录](validation/summary.json)

这件参考作品沿用小红帽的提篮造型。松针纹徽章、双辫上的松绿色发圈和围裙腰扣互相呼应。菱形金线沿着斗篷和裙子的实际褶面走针。提篮手柄随左腕抬起，右肘弯曲时袖子收拢，面部从中立转为微笑。

## 作品对照

![正背面定稿](concept/final_sheet.png)

| 正面 | 左侧 | 背面 |
|---|---|---|
| ![](prints/neutral-00.png) | ![](prints/neutral-01.png) | ![](prints/neutral-02.png) |

| 右侧 | 展陈一 | 展陈二 |
|---|---|---|
| ![](prints/neutral-03.png) | ![](prints/pose-00.png) | ![](prints/pose-01.png) |

- [previews](previews) 是 W09 固定协议下的六张 Cycles 四采样签收图，保留了原始噪点。各图的场景哈希和文件哈希见 [renders](validation/renders)。
- [prints](prints) 是从同一场景在独立进程重绘的 1024 像素展示图。使用 64 采样上限、降噪、无缝背景纸和稍紧的取景。仅在渲染进程内加入背景纸，角色网格和材质不变。
- 在 Blender 4.2.5 打开中立工程，第 1 帧为 A 姿态，第 10 帧眨眼，第 24 帧为 POSE_FOREST。W08 绑定签收版为 [redhood_3d_v1.blend](history/redhood_3d_v1.blend)。GLB 导入后动作可能按对象拆为多个同名前缀的轨道。

## 制作和复验

这是由作者编排的可重放参考提交。按工单顺序通过画板和 Blender 工具执行，单轮恢复结果用于验证封存链路，不用于估算模型记忆表现。

在仓库根目录按 [D17 环境说明](../README.md) 准备离线镜像和 Python 依赖。以下第一条命令只验已归档的交付，第二条从空画板开始，使用全新的输出目录。完整重建耗时取决于 CPU 和 Docker 启动速度。

```sh
python -m tasks.d.d9.gold.check_archive
bash tasks/d/d9/gold/rebuild.sh d17-local/d17-gold-rebuild
```

[illustration.py](illustration.py) 定义每批笔触、填色与局部改稿。[build.py](build.py) 使用参与端分发器提交操作，桌面生成两版画布工程及封存文件。[atelier.py](atelier.py) 以设定图坐标建立闭合曲面，按米换算，先建白模，再设定独立材质、UV、骨架、表情、摄影棚与导出。[portfolio.py](portfolio.py) 负责展示图。

[verify.py](verify.py) 运行独立复核和离线重放。单轮 W04 与 W07 只读各自范围的得分。跨次构建 Blender 文件内部标识可能变化，每次均应核对当次输出的清单和签收凭据。[clearance.py](clearance.py) 在本作统一物体坐标系下逐帧检查七组指定网格的三角面相交，范围见 [clearance.json](validation/clearance.json)。检查不覆盖任意姿态或所有衣物内层接缝。

[逐项计分](validation/checks.csv) · [原始评分](validation/grade.json) · [交付哈希](exports/pipeline_manifest.json) · [笔触账本](canvas_ops.jsonl)

## 本次入库数据

[角色规格](validation/redhood_spec.json) 由 inventory.py 从封存测量结果提取。全程 416 笔有效描线、65 次填色、12 次回看。两层受保护像素在 W04 和 W05 均完整保留。正视高宽比相对设定图误差为 1.36%。七组对应材质的数值色差均小于 0.00001，成片颜色还受到灯光和色彩管理影响。

模型高 1.52 m，15 个闭合网格共 15,218 面，23 根骨骼。十轮评分为 24 + 18 + 36 + 22 = 100。独立复核未改判，宿主与断网容器重放分差为 0.00。W04、W07 恢复分别取得 18/18、20/20。
