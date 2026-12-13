# 栗页 · Folio
### D01 · 折耳低模 · 图书馆守门猫

[主图工程](scene/folio.blend) · [中立工程](scene/scene.blend) · [蒙皮 GLB](exports/cat.glb) · [八向图](previews/) · [场景照](plates/) · [验收记录](evidence/checks.csv) · [原题](../)

![栗页坐在两本图书馆藏书上，窗光照亮耳尖和书签](plates/folio.png)

**100 / 100**　五轮封存，21 项计分检查全部通过。整猫及配饰共 **2,944 个三角面**，导览端只需载入一个带材质和骨架的 GLB。

栗页是阅览室的折耳小馆员。它的两只耳朵从耳根拱起，再沿额角翻下，侧面能看清弯折处的阴影。尾巴绕过后腿，露出奶油色的尾尖。铜铃正面画了一本摊开的书，和书封烫金、项圈珐琅上的四芒星一起构成藏书印记。

| 夜读 · 转头、抬尾 | 玉色虹膜和折耳 |
| --- | --- |
| [![夜读](plates/storytime.png)](plates/storytime.png) | [![正脸近景](plates/cameo.png)](plates/cameo.png) |
| **铜铃、吊环和珐琅** | **后背虎斑和尾部轮廓** |
| [![铜铃细节](plates/bookplate.png)](plates/bookplate.png) | [![背面](plates/stacks.png)](plates/stacks.png) |

![从书桌上方看向栗页](plates/sunbeam.png)

## 制作过程

![从左到右为白模线框、部件试色、完整花纹](plates/process.png)

这张图将 W01、W02、W03 的实际封存模型置于 W04 的同一组灯光下。第一只叠加了线框，第二只展示部件和基础配色，第三只展示完成的纹样。使用 Blender 4.2.5 LTS 与 CPU Cycles 制作。角色、贴图、台灯、藏书和窗格等均由 [build.py](build.py) 在本地生成。沿用 D03 金标准的截面建模、分轮制作和复核工具，为折耳猫重新设计了轮廓、毛色、配饰和场景。

| 工单 | 主要检查 | 得分 |
| --- | --- | ---: |
| W01 | 白模、比例、四爪贴地、坐标 | 19.8 / 19.8 |
| W02 | 拓扑、前折耳、坐姿、铜项圈与铃铛 | 25.2 / 25.2 |
| W03 | UV、独立 PBR 材质、平面着色 | 10.8 / 10.8 |
| W04 | 绑定、头尾变形、相机和灯光、八向图 | 23.4 / 23.4 |
| W05 | 保持委托要求、尺寸与接地复查、GLB 往返 | 20.8 / 20.8 |

- 肩高 310 mm，头身纵长 433.694 mm。中立时四爪下沿均在 Z = 0。按评分器的取样方式，左右耳最前点高约 488.90 mm，比各自上下界中点低约 39.02 mm。
- 身体和四肢在肩、髋处连续相接。整猫分为 17 个独立的闭合网格，全部平面着色。躯干用五个 UV 岛承载同一套花纹。导出时保留 12 种材质和 10 张内嵌 PNG，头部、尾巴、两耳、四爪、五官和铜饰均可编辑。
- [主图工程](scene/folio.blend) 已切换到图书馆和主图相机。按 F12 可直接渲染。原始 [中立工程](scene/scene.blend) 默认启用正视相机，角色、地面、镜头、灯光和可选图书馆在编号 01 至 05 的集合。两份工程的猫体坐标、三角索引和 UV 数据校验值相同。
- 在 Blender 中选中 `cat__root__rig`，打开动作编辑器并加载 `Reading • pose study`。第 1 帧为中立姿态，第 33 帧转头抬尾，第 65 帧复位。工程默认解除当前动作，保留动作数据块。GLB 以中立姿态交付，只携带猫、配饰与 27 根骨骼。场景和动作练习保留在 Blender 工程中。

## 八向验收

从正面向 +X 每隔 45° 拍摄一次，八张均为 1024 × 1024 原始 PNG。另有六张 1536 × 1536 的场景照和一张 2560 × 1001 的制作过程图。附加展示图不参与计分。

| 正面 | 45° | 90° | 135° |
| --- | --- | --- | --- |
| [![0](previews/view-00.png)](previews/view-00.png) | [![45](previews/view-01.png)](previews/view-01.png) | [![90](previews/view-02.png)](previews/view-02.png) | [![135](previews/view-03.png)](previews/view-03.png) |
| **背面** | **225°** | **270°** | **315°** |
| [![180](previews/view-04.png)](previews/view-04.png) | [![225](previews/view-05.png)](previews/view-05.png) | [![270](previews/view-06.png)](previews/view-06.png) | [![315](previews/view-07.png)](previews/view-07.png) |

## 独立复核

基线 `9dd0c7b6552a32dc9cf458afdc51f42429865eb8`，公开题号 D01，运行模块 D1。`cat-pipeline-en/1` 工单和 `d1-score/1` 评分器均未改动。这是金标准作品验收，本次没有额外发起模型盲测。

| 作品或仓库对照 | 宿主 | 断网 Docker | 差值 |
| --- | ---: | ---: | ---: |
| 栗页 | 100.0 | 100.0 | 0.00 |
| reference | 100.0 | 100.0 | 0.00 |
| blank | 0.0 | 0.0 | 0.00 |
| flat-card-shortcut | 0.0 | 0.0 | 0.00 |
| floating-or-clipping | 87.9 | 87.9 | 0.00 |

五份提交各有 33 行检查记录，宿主和容器逐字节一致。悬浮样例抬高 30 mm，失去四爪、原点、坐姿和终稿贴合四项共 12.1 分。另将金标准的五轮封存件复制到独立目录，重新执行容器重放，分数和逐项记录的 SHA-256 均与正式运行一致。

- [完整评测](evidence/grade.json) 包含几何与可编辑性 70.2、视觉交付 9.0、委托保持 10.0、交换格式 10.8。W03、W04、W05 的面数、平面着色和折耳检查全部通过，保持率与 retention AUC 均为 1.0。
- [单轮复验](evidence/prefix.json) 从 W04 快照重做 W05，5 项通过，实得 20.8 / 20.8。单轮协议只记录实际观察的分数，故 `valid=false`、`total=null`。完整运行和单轮的 W05 快照树哈希一致，完整性错误均为空。D01 共五轮，未要求额外交付历史版。W04 与 W05 的中立工程逐字节一致。详见[各轮回执、对照、拓扑和重放记录](evidence/replay.json)。
- [动作检查](evidence/motion.json) 覆盖连续 65 帧。四爪始终贴地，头、尾峰值顶点位移分别为 55.76 和 61.52 mm，末帧复位。每个闭合网格均未发现非相邻三角面自交，14 对预设嵌接关系保持不变。例如眼与头、耳与头、吊耳与铃铛彼此相接，项圈与铃铛均未穿入身体。另附[两姿态逐件测量](evidence/fit.json)。
- [GLB 包内核对](evidence/glb.json) 逐张验证内嵌 PNG 的 SHA-256 和材质贴图链接。官方回读的双向采样距离 P95 约 0.001 mm。猫体材质均无自发光，官方记录的 `emission_preserved=false` 对 D01 不计分。发光窗格与灯具仅用于布景。
- [独立回读](evidence/delivery.json) 直接枚举 GLB 中的 17 个网格节点，并分别按默认设置和 `disable_bone_shape=True` 导入。默认导入额外创建的 `Icosphere` 用于骨骼显示，关闭后恰有 17 个网格。两次对头、尾骨分别施加 0.15 弧度局部 Z 轴旋转，最大位移均为 29.42 和 62.32 mm。

## 复现

按 [D1 环境说明](../../../README.md) 准备 `lwm-d1-blender:4.2.5`。从仓库根目录运行，选择允许 Docker 挂载的空输出路径。制作和重放均调用仓库的离线运行器，容器关闭网络，根文件系统只读。独立宿主重放仅供本目录的可信生成物使用。

```bash
export PYTHONPATH=.
G=tasks/d/d1/questions/d01/gold
RUN="$PWD/runs/d01-folio"
mkdir -p "$PWD/runs"
python "$G/publish.py" "$RUN" --jobs 3
python "$G/publish.py" "$RUN" --gallery --jobs 3
python "$G/publish.py" "$RUN-prefix" --prefix-run "$RUN"
python -m tasks.d.d1.run replay "$RUN"
python "$G/host_check.py" "$RUN" "$RUN-host" --blender blender
for c in reference blank floating-or-clipping flat-card-shortcut; do
    python -m tasks.d.d1.run control "$RUN-$c" --case d01 --backend b0 --control "$c"
    python "$G/host_check.py" "$RUN-$c" "$RUN-$c-host" --blender blender
done
blender -b --disable-autoexec --offline-mode --python-exit-code 1 \
  "$RUN/snapshots/5/scene/scene.blend" -P "$G/check_motion.py" -- "$RUN/motion.json"
blender -b --disable-autoexec --offline-mode --python-exit-code 1 \
  "$RUN/snapshots/4/scene/scene.blend" -P "$G/process.py" -- "$RUN/snapshots" "$RUN/process.png" 2560 48
blender -b --disable-autoexec --offline-mode --python-exit-code 1 \
  -P "$G/check_delivery.py" -- "$G" "$RUN/delivery.json"
python -m pytest -q "$G/test_gold.py" tests/test_creation.py
(cd "$G" && sha256sum -c SHA256SUMS)
```

`--gallery` 从第五轮中立场景创建 `edition/folio.blend` 和六张 `plates/*.png`。发布包将该工程移到 `scene/`，将过程图收进 `plates/`。复核脚本使用同一验收探针和计分器，只转换宿主文件路径。封存哈希包含权限位，复制运行目录请使用 `cp -a` 保留权限。普通复制在本机把文件权限从 644 改成 600，首次副本因此触发完整性拒绝。保留权限的副本已重放通过。渲染时间元数据与采样可能随机器变化，校验清单对应本次发布的文件。

### 内部归档

归档保留五轮封存、单轮重做、四组对照、宿主复核和独立容器重放记录。公开发布包已包含两份工程、GLB、全部截图、复现脚本与验收摘要。

| 仅保留在项目存储中的归档 | 字节 | SHA-256 |
| --- | ---: | --- |
| `/mnt/oss/CPU-DEV/results/d01-folio-bf227b73/d01-seals.tar.zst` | 52,974,892 | `9febf0dcdf10dc7e377a3d01388b808a7736bf1aba59b2bd223ea5c34e29641d` |
