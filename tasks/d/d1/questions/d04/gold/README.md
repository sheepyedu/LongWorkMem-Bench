# D04 · 晨伸的胖橘

[![Marmalade 闭起眼睛，前爪向前探，尾巴在头顶卷成问号](gallery/catnap.png)](gallery/first-light.png)

[Marmalade 的 Blender 工程](scene/scene.blend) · [单猫 GLB](exports/cat.glb) · [规格表](exports/cat_spec.json) · [白模](history/cat_white.blend) · [上色版](history/cat_v1.blend)

胖橘刚睡醒，两只前爪在湖蓝色毡垫上向前推，后腿撑住身体，尾巴从背后卷成一个问号。背纹顺着脊线分叉，额头的深橘色条纹收在眉梢上方。眼睛、腮垫、胡须、小舌头和铜铃都能单独编辑。角色、花纹、缝边垫和摄影棚全部由本目录的脚本生成，无外部模型或参考图依赖。

## 打开工程

用 Blender 4.2.5 LTS 打开 [scene.blend](scene/scene.blend)，按 F12 渲染默认机位。工作视图隐藏了环形背景和叠加层，方便绕角色观察。按 Shift + Alt + Z 切换叠加层。场景按米计量，前方为 −Y，四爪落在 Z = 0。

在大纲视图中选中 `cat__root__rig`，进入动作编辑器。骨架对象的自定义属性 `Catnap` 同时控制双眼和四个高光。第 16 帧的抬头动作让肩颈、两耳、铜铃和尾巴一起动，脚掌留在原位。

| 想看的状态 | 骨架动作 | 帧 | Catnap |
| --- | --- | ---: | ---: |
| 中立伸展 | `Stretch` | 1 | 0 |
| 抬头甩尾 | `Sun Salute` | 16 | 0 |
| 闭眼微笑 | `Sun Salute` | 16 | 1 |

GLB 保留骨骼动作、UV、PBR 材质、四张内嵌色图和六个 `Catnap` 形态键。GLB 不携带 Blender 驱动器，需将两眼及四个高光的同名形态键设为相同的值。Blender 的细小程序凹凸、毡垫、相机和灯光保留在工程内。导入器可能在动作名后加上骨架名，并为骨骼创建名为 `Icosphere` 的显示辅助物。GLB 本体只含 31 个角色网格。

## 摄影棚展示

| 晨光 | 正面伸展 | 抬头 |
| --- | --- | --- |
| [![晨光](gallery/first-light.png)](gallery/first-light.png) | [![伸展](gallery/stretch.png)](gallery/stretch.png) | [![抬头](gallery/rise.png)](gallery/rise.png) |
| 侧面轮廓 | 环纹卷尾 | 脊线与背纹 |
| [![侧面](gallery/profile.png)](gallery/profile.png) | [![背面](gallery/plume.png)](gallery/plume.png) | [![俯视](gallery/zenith.png)](gallery/zenith.png) |
| 眼睛与胡须 | 奶油色爪尖 | 铜铃和吊环 |
| [![肖像](gallery/portrait.png)](gallery/portrait.png) | [![爪尖](gallery/mittens.png)](gallery/mittens.png) | [![铜铃](gallery/brass.png)](gallery/brass.png) |

含封面共十张 [Cycles 展示图](gallery/)，均在只读终稿上以 48 采样、1024 × 1024 渲染。背面机位关闭前侧补光，铜铃微距单独布光。所有视图均为 Blender 直出。

## 标准八视角

| 正面 0° | 45° | 90° | 135° |
| --- | --- | --- | --- |
| ![0°](previews/view-00.png) | ![45°](previews/view-01.png) | ![90°](previews/view-02.png) | ![135°](previews/view-03.png) |
| 背面 180° | 225° | 270° | 315° |
| ![180°](previews/view-04.png) | ![225°](previews/view-05.png) | ![270°](previews/view-06.png) | ![315°](previews/view-07.png) |

八张 [验收原图](previews/) 由 W04 的标准工具逐张拍摄，透明背景，Cycles 16 采样，1024 × 1024。W05 的工程和原图与 W04 逐字节一致。从 W05 重绘后按解码 RGBA 检查，排除渲染日期和耗时等元数据的影响。

## 五轮验收

[D04 工单](../question.json) 使用 D1 的 `cat-pipeline-en/1` 和 `d1-score/1`。本作品通过仓库的工具接口执行五轮创作，使用本目录的建模程序，未调用参评模型。没有更改工单、评分器或权重。

| 窗口 | 交付与复核 | 得分 |
| --- | --- | ---: |
| W01 | 26 个白模网格，面向 −Y。肩高 272 mm，头身合长 562 mm | 19.8 / 19.8 |
| W02 | 31 个闭合网格，7,966 个三角面。双前爪均伸出躯干前沿 235 mm，四爪贴地 | 25.2 / 25.2 |
| W03 | 31 件均有非退化 UV。四张 2048 × 768 花纹色图打包进工程 | 10.8 / 10.8 |
| W04 | 25 骨，4,041 个顶点有归一化权重，两套动作，独立相机和灯光集合，八张转台图 | 23.4 / 23.4 |
| W05 | 保留中立姿势与尺寸，干净重开单猫 GLB，复核几何、材质与骨架 | 20.8 / 20.8 |

宿主 Blender 和断网容器各为 **100/100**，分差 **0.00**。21 个计分项和 13 个过程项共 34 行结果一致。W02–W05 的委托留存全部通过，`retention_auc = 1.0`。从相同 W04 封存件独立执行 W05，得到 20.8/20.8，7 行检查和 GLB 字节与全流程一致。独立 W05 只计该轮观察分。两份历史文件分别直接取自 W01、W03，供编辑与教学使用。

- [分数](validation/grade.json) · [分项](validation/checks.csv) · [重放](validation/replay.json) · [尺寸和接地](validation/fit.json) · [像素复核](validation/redraw.json) · [文件校验](manifest.json)
- [接触与权重检查](validation/clearance.json)覆盖动作的 30 个整数帧和抬头时 10 档闭眼状态。逐对检查三角面相交，包含装配接缝白名单和非相邻三角面自交检查。未发现名单以外的交叉，四爪始终贴地。胡须根、口鼻、关节、吊环等需要装配接触，闭眼时眼部高光缩进头部。此检查范围限于这些离散状态。
- [额外的 GLB 重开验证](validation/roundtrip.json)在空场景导入后，用同名网格的世界坐标顶点做双向最近邻比对。三种展示状态的最大偏差小于 0.0005 mm，四张内嵌纹理的字节完全一致。此结果和评分表中独立表面采样的第 95 百分位距离使用不同测量方法。

另用 D1 自带的单猫对照程序校准，`reference` 得 100，`blank` 和 `flat-card-shortcut` 均为 0，`floating-or-clipping` 得 81.9。最后一项在着地、原点、姿势、委托留存和终稿尺寸接地复核合计扣 18.1 分。可用 `python -m tasks.d.d1.questions control d04 RUN_DIR --images --control NAME` 分别复验，每个对照使用新目录。

## 复现与校验

在仓库根目录使用 Python 3.11+ 及 Pillow。检验本目录中的成品无需 Blender 或网络。

```bash
export PYTHONPATH=.
G=tasks/d/d1/questions/d04/gold
python "$G/package.py"
```

从零重建需按 [D1 说明](../../../README.md)准备离线镜像 `lwm-d1-blender:4.2.5`、仓库 Python 环境及宿主 Blender 4.2.5。以下示例使用两个新的输出目录。宿主重放仅用于自己从这套脚本生成的可信工程。

```bash
R=rollout/d04/d04-rebuild
python "$G/reproduce.py" "$R" --jobs 2
python "$G/replay.py" "$R" /path/to/blender
python "$G/package.py" "$R" rollout/d04/d04-export
```

[建模和材质](atelier.py)、[独立机位与接触检查](plates.py)、[五轮生成](reproduce.py)、[重放](replay.py)、[GLB 精度复核](roundtrip.py)及[打包校验](package.py)都在本目录。重拍单个机位可用 `--only render --shots catnap`。不同机器和不同次保存可能产生不同的时间戳与二进制哈希，跨次重建应复核同一轮次的分项结果和像素。
