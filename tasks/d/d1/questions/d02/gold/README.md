# D02 · 伯爵茶的午后

[![奶油色的布偶猫把爪子揣在身下，守着刚沏好的茶和三枚马卡龙](gallery/salon.png)](gallery/salon.png)

[Blender 完整场景](scene/scene.blend) · [单猫 GLB](exports/cat.glb) · [规格表](exports/cat_spec.json) · [白模](history/cat_white.blend) · [上色版](history/cat_v1.blend)

四点钟，布偶猫 Earl Grey 在茶桌上揣好前爪，大尾巴从身后绕到一侧。眉须从烟灰色面罩上方伸出，眼睛里映着两点窗光。项圈的一线蓝釉与描金茶杯相呼应。猫、毛色、梳毛曲线、餐瓷和点心均由本目录的脚本生成，无需另行下载模型或贴图。

## 打开与摆姿

用 Blender 4.2.5 LTS 打开 [scene.blend](scene/scene.blend)，按 F12 拍摄茶桌。初始视口使用实体模式，按 Shift + Alt + Z 切换叠加层。场景按米计量，Z 向上，猫面向 −Y。所有纹理均已打包进文件。

从大纲视图选择 `cat__root__rig`，在动作编辑器切换动作。骨架对象的自定义属性 `Slow Blink` 联动两只眼睛、上眼睑和四个高光。调到 1 会闭眼，调回 0 睁眼。

| 展示状态 | 动作 | 帧 | Slow Blink |
| --- | --- | ---: | ---: |
| 正面揣手 | `Loaf` | 1 | 0 |
| 侧耳听声 | `Teatime` | 16 | 0 |
| 慢眨眼 | `Teatime` | 16 | 1 |

[完整工程](scene/scene.blend)保留了摄影棚和 11 层、共 111,305 根 Blender 毛发曲线。曲线按毛流分区，根部通过 `Silk` UV 跟随蒙皮。要看毛发和环境光，请使用 Cycles。在 `04 • Hand combed silk` 集合中可单独调整各层。

[GLB](exports/cat.glb) 适合查看单猫的网格、蒙皮、动作和 PBR 材质。毛色和表面细节由七张颜色图及六张切线空间法线图呈现。原生毛发曲线、表情驱动器和茶桌布景留在 Blender 工程内，因此 GLB 的轮廓更贴身。导入后同步设置八个同名的 `Slow Blink` 形态键即可复现眨眼。Blender 导入器可能会额外创建一个供骨骼显示的 `Icosphere`。

## 同一机位看制作过程

| W01 白模 | W03 贴图与配饰 | W04 原生毛发 | W05 单猫 GLB 重开 |
| --- | --- | --- | --- |
| [![白模](comparison/white.png)](history/cat_white.blend) | [![毛色与配饰](comparison/paint.png)](history/cat_v1.blend) | [![梳毛后](previews/view-01.png)](scene/scene.blend) | [![GLB 重开](comparison/glb.png)](exports/cat.glb) |

点图打开相应的模型。[三张补拍图](comparison/)与标准图使用同一套 45° 正交相机、灯光和 16 采样设置。[来源记录](validation/provenance.json)列出补拍使用的快照与转台脚本哈希。全套共有 23 张独立 PNG，表中第三张复用了八视角中的一张。

## 摄影棚

| 揣手 | 侧耳 | 眨眼 |
| --- | --- | --- |
| [![正面揣手](gallery/loaf.png)](gallery/loaf.png) | [![听到声音时转头](gallery/call.png)](gallery/call.png) | [![在茶桌前闭眼](gallery/blink.png)](gallery/blink.png) |
| 侧面轮廓 | 尾巴的毛流 | 俯看背部 |
| [![侧面](gallery/profile.png)](gallery/profile.png) | [![背面与卷尾](gallery/plume.png)](gallery/plume.png) | [![俯视](gallery/zenith.png)](gallery/zenith.png) |
| 蓝眼与眉须 | 爪部重点色 | 铜铃与蓝釉 |
| [![面部特写](gallery/portrait.png)](gallery/portrait.png) | [![前爪特写](gallery/mittens.png)](gallery/mittens.png) | [![项圈特写](gallery/brass.png)](gallery/brass.png) |

| 描金花口杯 | 马卡龙 |
| --- | --- |
| [![茶汤与描金瓷杯](gallery/porcelain.png)](gallery/porcelain.png) | [![三枚马卡龙](gallery/patisserie.png)](gallery/patisserie.png) |

含封面共十二张 [Cycles 展示图](gallery/)，均以 1024 × 1024、48 采样渲染。猫的独照隐藏了茶具和甜点，侧面、后侧和俯拍机位同步调整布景朝向。每个机位均从只读终稿重新打开。

## 标准八视角

| 正面 0° | 45° | 90° | 135° |
| --- | --- | --- | --- |
| ![0°](previews/view-00.png) | ![45°](previews/view-01.png) | ![90°](previews/view-02.png) | ![135°](previews/view-03.png) |
| 背面 180° | 225° | 270° | 315° |
| ![180°](previews/view-04.png) | ![225°](previews/view-05.png) | ![270°](previews/view-06.png) | ![315°](previews/view-07.png) |

[八张验收图](previews/)由 W04 的标准工具逐张拍摄。正交相机和中性灯光独立于摄影棚，背景透明，Cycles 16 采样，1024 × 1024。W05 直接沿用 W04 的场景和原图。[重绘记录](validation/redraw.json)比较 W05 重新拍摄与 W04 原图解码后的 RGBA 字节，排除了渲染耗时等元数据的差异。

## 五轮验收

[原题](../question.json)隶属 D1 单猫制作，工单版本为 `cat-pipeline-en/1`，评分版本为 `d1-score/1`。这是作者用 Blender 程序完成的参考作品。五轮都通过仓库的工作台执行，未改动工单和评分器，结果不计入参评模型统计。

| 窗口 | 交付与复核 | 得分 |
| --- | --- | ---: |
| W01 | 39 个白模网格。肩高 252 mm，头身合长约 488 mm，根在世界原点 | 19.8 / 19.8 |
| W02 | 44 个闭合网格，7,938 个三角面。双前爪在躯干前缘内约 22 mm，四爪贴地，铜项圈和铃铛单独建模 | 25.2 / 25.2 |
| W03 | 44 件均有非退化 UV。围脖和背毛分材质，共用连续的毛色和法线贴图 | 10.8 / 10.8 |
| W04 | 25 根骨骼，包括五节尾骨。4,053 个顶点的权重已归一化。相机和灯光独立成组，交付八张标准图 | 23.4 / 23.4 |
| W05 | 保持中立姿态、尺寸、接地和毛色，空场景重开 GLB 检查网格、材质与骨架 | 20.8 / 20.8 |

宿主 Blender 与断网容器分别重放，均为 **100/100**，分差 **0.00**。21 个计分项和 12 个过程项的记录逐行一致。W03、W04、W05 均保留蓝眼、奶油色躯干和深色面部与爪部，`retention_auc = 1.0`。从同一份 W04 封存件独立执行 W05，得到本轮 20.8/20.8，七行记录和 GLB 字节与连续执行的结果一致。

首版试跑为 92.8 分。W02 的躯干当时只用了一种材质，未通过品种特征检查。终版把细软的胸前围脖和较厚的背毛分别着色，单独控制粗糙度与掠射光下的光泽，重新执行了全部五轮。导入复验还检查了这两种材质是否仍用于实际的面，以及两者的粗糙度差异。

分区后首次取得满分时，同机位对照仍显示 GLB 的面罩和尾巴偏浅。Blender 4.2.5 在本例中把 `Sheen Weight` 当作开关，原本 0.15 的毛色光泽在导入后变为 1。终版只在导出进程中把光泽强度乘进 `Sheen Tint`，保留了原生场景的单独控制项。调整前后均为 100 分。对 W03 和 GLB 的 45° 图逐像素比较，两图 Alpha 均大于 250 的部分，RGB 三通道的平均绝对差从约 11 降至 0.014，通道取值范围为 0 至 255。终版数值见清单的 `coat_comparison`。

- [总分](validation/grade.json) · [逐项结果](validation/checks.csv) · [重放](validation/replay.json) · [尺寸和接地](validation/fit.json) · [文件清单与封存哈希](manifest.json)
- [接触检查](validation/clearance.json)覆盖 30 个整数帧和第 16 帧的十档闭眼状态。四爪均贴地，未检出不相邻三角面的自交或预期装配接触以外的网格相交。口鼻、胡须根、配饰连接处和闭眼时缩入的高光等允许接触。该检查针对这 40 个状态下的角色网格，范围不包括逐根毛发或任意新姿态。
- [独立重开](validation/roundtrip.json)比较揣手、侧耳和闭眼三种状态下每个同名网格的世界坐标顶点集。双向最近邻最大距离小于 0.0003 mm。此处对比顶点，评分器另行比较表面采样点的第 95 百分位距离。13 张内嵌贴图的字节以及两眼、面罩、四爪、胸前和背部的指定纹理取样均与原工程一致。

同时复跑了 D1 的四个单猫对照。`reference` 得 100，`blank` 和 `flat-card-shortcut` 均为 0，`floating-or-clipping` 得 87.9。悬空样例在接地、轴向和原点、姿势、终稿尺寸与接地四项合计扣 12.1 分。可用 `python -m tasks.d.d1.questions control d02 RUN_DIR --images --control NAME` 分别复验，每个对照使用新目录。

## 复现与校验

在仓库根目录使用 Python 3.11 或更新版本以及 Pillow。仅校验成品无需 Blender 或网络。

```bash
export PYTHONPATH=.
G=tasks/d/d1/questions/d02/gold
python "$G/package.py"
```

从零重建需按 [D1 环境说明](../../../README.md)准备离线镜像 `lwm-d1-blender:4.2.5`、仓库 Python 环境及宿主 Blender 4.2.5。下面的命令使用两个新目录。宿主重放只用于自己生成的可信工程。

```bash
R=rollout/d02/d02-rebuild
python "$G/reproduce.py" "$R" --jobs 2
python "$G/replay.py" "$R" /path/to/blender
python "$G/stages.py" "$R"
python "$G/package.py" "$R" rollout/d02/d02-export
```

[建模、梳毛与材质](atelier.py) · [摄影与接触检查](plates.py) · [五轮生成](reproduce.py) · [宿主与容器重放](replay.py) · [GLB 复核](roundtrip.py) · [阶段补拍](stages.py) · [打包校验](package.py)

可在完整封存后运行 `python "$G/reproduce.py" "$R" --only render --shots portrait` 单独重拍肖像。不同次保存可能产生不同的场景哈希。清单用于核对这一批文件，跨次重建时应对照同批的评分、几何记录和重绘结果。
