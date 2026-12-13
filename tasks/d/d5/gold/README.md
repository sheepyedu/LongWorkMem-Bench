# D13 · 祭夜彩重

[![挥手展陈](gallery/greeting.png)](gallery/full.png)

以[月深ツキ的彩条和装设定图](../../../../docs/design/d13-d16/README.md)为依据，从二维手绘稿起稿。轮廓、眼部高光、鬓发卷曲、耳内绒毛、交领、五层裙褶、腰结、渐变狐尾与厚底木屐都由网格构成。未使用外部角色模型、贴片人物或原图贴图。原画及角色权利归权利人，本项目委托方确认已取得评测和公开分发本次衍生作品的授权，书面依据待补。该确认不构成对原图的再许可。

## 查看作品

打开 [scene.blend](scene/scene.blend) 查看中立交付版。在第 1 帧为骨架启用 `POSE_SHOWCASE`，为头部形态键启用 `POSE_SHOWCASE_face`，即可还原下方展陈姿态。头部的 `blink` 驱动双眼的辅助键。GLB 不携带 Blender 驱动器，独立编辑 GLB 时需联动双眼 `close`。导入 Blender 4.2.5 后动作可能带有对象名后缀。

| 正面 | 背面 | 左侧 | 右侧 |
| --- | --- | --- | --- |
| ![](previews/ortho_front.png) | ![](previews/ortho_back.png) | ![](previews/ortho_left.png) | ![](previews/ortho_right.png) |

| 展陈一 | 展陈二 | 全身 | 肖像 |
| --- | --- | --- | --- |
| ![](previews/showcase-00.png) | ![](previews/showcase-01.png) | ![](gallery/full.png) | ![](gallery/portrait.png) |

| 眨眼 | 微笑 | 张口 |
| --- | --- | --- |
| ![](gallery/blink.png) | ![](gallery/smile.png) | ![](gallery/mouth_a.png) |

| 隐去外衣与腰带后的内搭 | 背结与垂片 |
| --- | --- |
| ![](gallery/underlayer.png) | ![](gallery/obi.png) |

六张 `previews/` 为工具直接生成的 Cycles 1024 方图，保留原始采样噪点和逐图哈希。八张 `gallery/` 是在只读终稿上另外拍摄的 32 采样藤紫背景降噪图，不替换验收文件。另附 [W04 原版](history/character_v1.blend)、[GLB](exports/character.glb) 和[规格表](exports/character_spec.json)。

## 制作与验收

| 轮次 | 交付与复核 |
| --- | --- |
| W01 | 读取六幅裁图，在设定稿比例坐标中搭建 13 部件白模，12,606 个三角面 |
| W02 | 根据同一组样条与剖面重新细分轮廓、头发、狐尾和衣缘，24,656 个三角面 |
| W03 | 分离 11 类材质，按角色部件展开 UV，单独检查蓝色内搭 |
| W04 | 19 骨、归一化权重、三个面部表情，封存中立原版 |
| W05 | 右手抬升 0.450 米，头倾约 9°，微笑值 0.8 |
| W06 | 头饰从朱红漆面改为金色，金属度 0.88，发光 0.46。腰带下沿加边，贴合间距第 95 百分位约 3.3 毫米 |
| W07 | 独立相机与灯光集合，四张正交图和两张展陈图，复原中立姿态 |
| W08 | 终稿高 1.56 米，24,844 个三角面，空场景回读 GLB。原版与 W04 场景逐字节一致 |

在 `fox-sheet-score/2` 上，宿主与断网容器均为 100/100，16 项计分检查通过。W05 前缀单跑 W06 得 6/6，测量结果与完整运行相同。W03–W08 六次留存检查均通过。终稿正面、背面、侧面轮廓 IoU 分别为 0.7956、0.7932、0.6583，平均 0.7490。侧面是与原画差异最大的视角。三向标注来自手绘视图，不代表完整三维真值。

[分项检查](validation/checks.csv) · [总分和留存](validation/grade.json) · [重放](validation/replay.json) · [间隙核查](validation/clearance.json) · [文件校验](manifest.json)

在中立与展陈姿态下，用 Blender BVH 逐对检查发型与头、双眼、躯干、腰带、外衣以及尾巴与躯干，均为零相交。检查范围限于列出的七对表面和两个姿态。饰物、叠布、关节连接等存在装配接触。未验证任意新动作下的全网格无交叠。

## 复现

先按[离线说明](../README.md)准备固定镜像、项目 Python 环境和宿主 Blender 4.2.5。仅对本目录生成的可信参考件做宿主复放。在仓库根目录执行以下命令，参数一为新的独立目录。使用仓库的 control 运行环境记录人工编写的提交，不调用参评模型或原来的对照建模程序。

```bash
export PYTHONPATH=.
export D13_REFERENCE=/path/to/authorized/D13.jpg
python tasks/d/d5/gold/reproduce.py d13-gold-rebuild /path/to/blender
python tasks/d/d5/gold/package.py d13-gold-rebuild d13-gold-export
```

`atelier.py` 定义参数化网格和逐轮操作，`reproduce.py` 执行工单、封存、独立重放和前缀复测，`plates.py` 拍摄展示图并测量间隙，`package.py` 校验后另存交付件。历史版和图片的哈希用于同一运行内的取证。重新保存的 Blender 文件可能因元数据而改变字节。
