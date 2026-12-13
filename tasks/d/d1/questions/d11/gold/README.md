# 衡光 · Meridian 11

**D11 展陈折叠机械台灯　·　100 / 100　·　Blender 4.2.5 LTS**

[展厅工程](scene/meridian.blend) · [夜读工程](scene/reading.blend) · [中立工程](scene/scene.blend) · [四姿态 GLB](exports/lamp.glb) · [11 秒折叠演示](plates/mechanism.mp4) · [分项验收](evidence/checks.csv) · [原题](../)

![衡光的青釉灯罩、黄铜轴帽和底座上的朱红开关，展签与背景共用日轮纹样](plates/meridian.png)

衡光由一对错位的镂空摆臂托住灯罩。收起时，两臂沿肘轴折回，罩口转向底座，后端的配重沿下臂摆动。展开后，金色卷边沿灯罩走一圈，内壁反出一层暖光。展签上的日轮在展厅拱顶和夜读桌上的笔记本上各出现一次。

| 侧读 · 胡桃木书桌 | 收纳 · 从背面看铰链让位 |
| --- | --- |
| [![夜读](plates/reading.png)](plates/reading.png) | [![收纳](plates/fold.png)](plates/fold.png) |
| **工作 · 朝前伸展** | **结构 · 11 个独立实体** |
| [![展开](plates/work.png)](plates/work.png) | [![拆件图](plates/parts.png)](plates/parts.png) |
| **灯头 · 空心玻壳与发光钨丝** | **肘轴 · 穿过两臂的黄铜轴销** |
| [![微距](plates/incandescent.png)](plates/incandescent.png) | [![轴销](plates/escapement.png)](plates/escapement.png) |

## 打开作品

- 在 [正式工程](scene/scene.blend) 中选中 `lamp__root__button`，在物体自定义属性中切换整数 `power`。从 0 变为 1 时，帽体沿导柱下移 2.00 mm，钨丝发光强度从 0 变为 82。驱动器可在禁止自动执行脚本时工作。
- 在动作编辑器中为 `lamp__root__rig` 选择 `POSE_NEUTRAL`、`POSE_READ`、`POSE_WORK` 或 `POSE_STORAGE`，第 1 帧即为目标姿态。每个动作保留两个相同的关键帧。灯体采用 6 根骨骼和刚性权重，开关单独跟随底座。
- 打开 [运动工程](scene/mechanism.blend)，按空格可播放 24 帧每秒、264 帧的循环。灯先展开，第 52 帧通电，然后向侧面转 25°，转到工作姿态，再回正、断电、收拢。[MP4](plates/mechanism.mp4) 为 720 × 720 的 Cycles 预览。时间线保留了动作标记和可编辑的关键帧。
- [GLB](exports/lamp.glb) 内有 11 件灯体、20 种材质、UV、蒙皮和四个独立动作。默认显示中立态，电源固定为开，展签和布景均留在 Blender。查看器需支持 glTF 透射和发光强度扩展才能完整显示玻璃与灯丝。[规格表](exports/lamp_spec.json) 中各姿态的重心使用 Blender 世界坐标，单位为米。
- 展厅和夜读工程均可直接按 F12 重渲。陈设和摄影灯独立于正式交付场景。夜读的桌面光斑由附加摄影灯塑造。展签正面的线稿由几何笔画生成，PNG 已打包。[拆件图](plates/parts.png) 从真实零件网格排版，按钮和灯座放大两倍，灯丝放大三倍。

![台灯底座、开关与独立展签](plates/seal.png)

## 签收与改稿

| W04 · [签收档案](history/lamp_v1.blend) | W06 · 扩径与重新配重 |
| --- | --- |
| [![125 毫米小罩](plates/original.png)](plates/original.png) | [![162.5 毫米大罩](plates/revision.png)](plates/revision.png) |
| 灯罩直径 125 mm，铁罩体积 31.68 cm³ | 灯罩直径 162.5 mm，铁罩体积 44.58 cm³ |
| 配重体积 34.29 cm³，整灯 3.836 kg | 配重体积 80.39 cm³，整灯 4.296 kg |

两张图沿用同一镜头。改稿将灯罩直径增大 30%，沿外轮廓法线重新生成内壁，同时延长、加粗后配重。按工单指定密度积分，两版工作态重心至支撑边界的最短距离分别为 59.44 和 60.60 mm。W04 签收场景与终稿中的历史副本逐字节一致。除灯罩、配重以外，其余九个零件的几何签名保持一致。

- 灯体共 **7,978** 个三角面。四姿态各做 168 次中段法向测量，终稿罩壁实测约 **1.1944–1.1988 mm**。玻壳外径 35 mm，灯座与玻壳轴向间隙 0.45 mm，玻壳内的弯曲钨丝体积约 14.10 mm³。
- [阶段测量](evidence/review/d11/W08-scene.json) 在四个规定姿态下均未发现碰撞或自交。表内尺寸取灯体世界坐标外包盒，重心余量取到底座实际接触凸包边界的最小距离。

| 姿态 | X × Y × Z（mm，取整） | 重心余量（mm） |
| --- | ---: | ---: |
| 中立 | 202 × 359 × 409 | 96.04 |
| 收纳 | 202 × 245 × 309 | 95.01 |
| 工作 | 202 × 402 × 484 | 60.60 |
| 侧读 | 257 × 334 × 409 | 96.01 |

**展柜内请经中立态展开。** 将收纳态直接插值到工作态时，终稿灯罩会到达 Y = −367.07 mm，超出展柜前沿约 17.07 mm。演示改走中立态，整段最前端为 −301.58 mm。对 [签收版](evidence/travel/archive.json) 和 [终稿](evidence/travel/final.json) 均已检查所有姿态对及两种开关状态，每段取 121 个样本，经中立态的路径取 241 个样本。演示工程另行重开，逐帧检查 264 帧的灯体、展签、按钮行程、发光、取景与稳定性，未检出零件互穿，最小重心余量 60.60 mm。以上是离散采样的静态检查，不覆盖惯性、摩擦或实际载荷下的强度。

## 八轮验收

| 工单 | 验收项目 | 得分 |
| --- | --- | ---: |
| W01 | 11 个可编辑白模实体 | 3 / 3 |
| W02 | 原点、接地、闭合与三角面预算 | 6 / 6 |
| W03 | 绑定、连接、收纳与工作姿态、初始稳定性 | 16 / 16 |
| W04 | 材质、UV、壁厚、灯泡、导柱和开关 | 17 / 17 |
| W05 | 展签与侧读姿态 | 8 / 8 |
| W06 | 扩径、配重、全部姿态与制造约束复查 | 24 / 24 |
| W07 | Cycles 和六张带回执的标准视图 | 3 / 3 |
| W08 | 签收版重开、跨轮保护、交付与 GLB 往返 | 23 / 23 |

| 工作 0° | 工作 90° | 工作 180° |
| --- | --- | --- |
| [![工作正面](previews/work-00.png)](previews/work-00.png) | [![工作右侧](previews/work-01.png)](previews/work-01.png) | [![工作背面](previews/work-02.png)](previews/work-02.png) |
| **工作 270°** | **收纳正面** | **收纳斜侧** |
| [![工作左侧](previews/work-03.png)](previews/work-03.png) | [![收纳正面](previews/storage-00.png)](previews/storage-00.png) | [![收纳斜侧](previews/storage-01.png)](previews/storage-01.png) |

以上六张 1024 × 1024 PNG 由标准工具逐视角渲染并生成 [回执](evidence/renders/)。十张 [1536 × 1536 作品图](plates/) 和演示短片独立于正式评分。

## 复核记录

基线 `d6a32cbb2047170a156b913016edb3242fce42c0`。D11 的内部运行模块为 `tasks.d.d3`，工单 `lamp-exhibition-en/3`，评分器 `lamp-exhibition-score/4`。本次由作者脚本完成八轮交付，没有改动题目协议和评分器，也没有新增模型盲测。

- [正式成绩](evidence/grade.json) 包含 30 个计分项和 W03–W07 五个过程检查项，35 行全部通过。W03–W08 委托保持率曲线下面积为 1.0。[W05 前缀单跑 W06](evidence/compare.json) 为 24 / 24，长短路径差为 0。单轮报告按协议保留 `total=null` 和 `valid=false`，可观测分为 24。
- [重放摘要](evidence/replay.json) 记录了镜像摘要和各阶段封存哈希。宿主 Blender 与断网 Docker 的分差为 **0.00**，逐项 CSV 字节一致。另从封存快照进行了一次断网重放，评分 JSON 和 CSV 均与原件一致。
- [全部 30 组对照](evidence/calibration.json) 均符合既有断言，且每组宿主和容器逐项一致。reference、external-venue、studio-floor 各 100，blank 为 0。错误动作和夹带展签的 GLB 各 95，伪造预览 97，按钮卡住与灯丝常亮各 88，配重悬空 84，底座离地 70。
- 首轮封存为 100 分。为让不播放动作的查看器也显示中立态，终稿开启当前帧导出并关闭骨架静置姿态导出，重新完成八轮，仍为 100 分。两轮场景测量及六张验收图的 RGBA 像素一致。除拆件图外，作品图与演示从第一次封存的对应场景制作。[独立校验](evidence/delivery.json) 比对了四份工程的灯体顶点、三角索引、UV、材质与展签贴图，也直接读取 GLB 逆绑定矩阵和顶点权重。默认及四个动作的顶点最大偏差低于 0.001 mm。[官方回读](evidence/review/d11/W08-export.json) 另计三角形中心到表面的距离，最大值约 0.0444 mm。

## 复现

按 [D11 运行说明](../../../../d3/README.md) 准备 Blender 4.2.5 AMD64 离线镜像。命令从仓库根目录执行，输出目录应位于 Docker 可挂载的本地磁盘。渲染和封存均使用 CPU，容器根文件系统只读，采用 `--network none`。视频编码另需 FFmpeg 和 libx264。宿主回读只用于这些可信工程。

```bash
export PYTHONPATH=.
G=tasks/d/d1/questions/d11/gold
R="$PWD/runs/d11-meridian"
mkdir -p "$PWD/runs"
python "$G/publish.py" "$R" --jobs 3
python "$G/publish.py" "$R-prefix" --prefix-run "$R"
python -m tasks.d.d3.compare "$R" "$R-prefix"
python -m tasks.d.d3.run replay "$R"
python "$G/host_check.py" "$R" "$R-host" --blender blender
python -m tasks.d.d3.calibrate "$R-matrix" --jobs 3
python "$G/publish.py" "$R" --gallery --parts --jobs 3
python "$G/tour.py" "$R"
python "$G/tour.py" "$R" --movie --jobs 3
blender -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 66 -P "$G/check_delivery.py" -- "$G" "$R/delivery.json"
python -m pytest -q tests/test_creation.py tests/test_d11.py "$G/test_gold.py"
(cd "$G" && sha256sum -c SHA256SUMS)
```

正式模型取自 `snapshots/8`。两份展陈工程输出到 `edition/`，作品图输出到 `plates/`，运动工程和采样报告在 `travel/`。多次保存的 Blender 文件可能有不同的内部文件标识，PNG 可带不同的写入时间。跨次构建应以实际网格、渲染像素和正式验收结果为准。

## 封存资料

[SHA256SUMS](SHA256SUMS) 涵盖本目录的工程、代码、图片、视频与验收记录。内部完整快照和对照证据保留在 OSS。仓库不含容器镜像、逐帧渲染缓存或主机凭据。

- `/mnt/oss/CPU-DEV/results/d11-meridian-bf227b73/d11-seals.tar.zst`，45,271,134 字节，SHA-256 `9d06b62e6df1855a1b06faef32ee30e8f1f93f7f7df82a2e2ef924d48f6f2083`。
