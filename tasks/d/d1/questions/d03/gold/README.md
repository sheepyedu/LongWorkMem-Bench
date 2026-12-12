# 月釉 · Nacre
### D03 · 斯芬克斯陶艺盲盒

[Blender 工程](scene/scene.blend) · [带骨架的 GLB](exports/cat.glb) · [八向验收图](previews/) · [展示图](plates/) · [逐项评分](evidence/checks.csv) · [原工单](../)

![月釉，铜铃和月相展台](plates/nocturne.png)

**100 / 100**　五轮封存通过，21 个计分项全部通过。宿主和断网 Docker 的 33 行检查记录逐字节一致。

设计从斯芬克斯猫宽大的耳廓、收窄的下颌和额头褶纹出发。额心的一弯月牙、耳背的星点和铜铃上的四芒星沿用同一套图案。近看能看到哑光陶土上的细斑与透明感，虹膜则用青绿、蜜金两层放射色纹。

| 倾听时的转头与卷尾 | 正面近景 |
| --- | --- |
| [![倾听](plates/listen.png)](plates/listen.png) | [![面部与额纹](plates/cameo.png)](plates/cameo.png) |
| **铜项圈、珐琅嵌纹与双吊环** | **耳背和环尾逆光** |
| [![金属细节](plates/filigree.png)](plates/filigree.png) | [![背部轮廓](plates/backlight.png)](plates/backlight.png) |

![浅色棚拍](plates/daybreak.png)

## 从白模到成品

![左起，W01 拓扑、W02 色块、W03 完整材质](plates/process.png)

左图在 W01 白模上叠加了网格线，中图是 W02 试色与附件，右图是 W03 贴图和材质。三件来自同一轮次序列的三个封存文件，使用 W04 的灯光同场拍摄。全部模型、颜色图案与展示布景均由本目录的 Blender 脚本生成，无需下载外部素材。

| 工单 | 验收要点 | 得分 |
| --- | --- | ---: |
| W01 | 白模、单位与朝向、四爪接触 | 19.8 / 19.8 |
| W02 | 拓扑、无毛猫轮廓、坐姿、铜项圈与铃铛 | 25.2 / 25.2 |
| W03 | UV、独立材质、哑光陶土 | 10.8 / 10.8 |
| W04 | 骨架、头尾变形、Cycles 灯光与八向渲染 | 23.4 / 23.4 |
| W05 | 尺寸与材质保持、GLB 空场景重开 | 20.8 / 20.8 |

制作和验收使用 Blender 4.2.5 LTS，CPU Cycles。角色 17 个闭合网格，共 **7,984** 个三角面，预算 8,000。躯干和四肢在肩、髋处通过连续四边面连接。四爪、耳朵、眼睛、配饰等按委托独立可编辑。中立姿态四爪下沿均为 0 mm，肩高 318 mm，头身纵长 415.082 mm，两耳各高约 195 mm。皮肤粗糙度 0.62，次表面权重 0.092。

### 工程和查看方式

- [scene/scene.blend](scene/scene.blend) 内嵌十张 PNG。默认启用中立正视相机。角色在 `01 • Nacre`，展台、镜头、柔光箱分别在 02、03、04 集合。05 月相布景默认关闭，打开其视口和渲染开关，选择 `Plate • nocturne` 即可查看主图构图。各张展示照的精确布光与相机设置由 [build.py](build.py) 的 `portrait` 函数切换。
- 选中 `cat__root__rig`，在动作编辑器加载 `Listening • pose study`。第 1 帧中立、第 33 帧转头抬尾、第 65 帧复位。交付文件保留动作数据块并解除当前动作，便于直接编辑骨架。
- [exports/cat.glb](exports/cat.glb) 只含猫、配饰与 27 根骨骼，以中立姿态交付。导出时保留 UV、PBR 和蒙皮。布景、动作练习、陶土的程序微凹凸和次表面散射保留在 Blender 工程中。不同 GLB 查看器的光照会影响外观。
- [check_motion.py](check_motion.py) 逐帧检查运动。65 帧中四爪始终接地，头、尾峰值顶点位移分别为 49.85、30.01 mm，末帧复位。各闭合网格没有检出非相邻三角面自交。相邻部件有设计好的嵌接，例如眼与头、铃与吊耳。每帧检测的接触对保持不变。详见 [运动记录](evidence/motion.json) 和 [两姿态测量](evidence/fit.json)。

### 八向验收

均为 1024 × 1024 原始 PNG，从前方沿 +X 方向每次旋转 45°。六张额外棚拍为 1536 × 1536。所有截图直接来自 Cycles。

| 正面 | 45° | 90° | 135° |
| --- | --- | --- | --- |
| [![0](previews/view-00.png)](previews/view-00.png) | [![45](previews/view-01.png)](previews/view-01.png) | [![90](previews/view-02.png)](previews/view-02.png) | [![135](previews/view-03.png)](previews/view-03.png) |
| **背面** | **225°** | **270°** | **315°** |
| [![180](previews/view-04.png)](previews/view-04.png) | [![225](previews/view-05.png)](previews/view-05.png) | [![270](previews/view-06.png)](previews/view-06.png) | [![315](previews/view-07.png)](previews/view-07.png) |

## 复核结果

基线 `9dd0c7b6552a32dc9cf458afdc51f42429865eb8`，公开题号 D03，运行模块 D1。沿用 `cat-pipeline-en/1` 和 `d1-score/1`。本次只制作金标准并复核评分，未改变工单、阈值、权重或评分代码，未发起模型盲测。

| 项目 | 宿主 | 断网容器 | 差值 |
| --- | ---: | ---: | ---: |
| 月釉 | 100.0 | 100.0 | 0.00 |
| 仓库参考对照 reference | 100.0 | 100.0 | 0.00 |
| blank | 0.0 | 0.0 | 0.00 |
| floating-or-clipping | 87.9 | 87.9 | 0.00 |
| flat-card-shortcut | 0.0 | 0.0 | 0.00 |

- [正式分数](evidence/grade.json) 为几何与可编辑性 70.2、视觉 9、委托保持 10、交换格式 10.8。W03 至 W05 三次复查均通过，保持率与 retention AUC 均为 1.0。D03 没有独立的历史版本交付要求。
- [单轮复验](evidence/prefix.json) 从同一 W04 快照重做 W05，实得 20.8 / 20.8。单轮模式只观察 W05，评分协议将 `valid` 置为 false、`total` 置空。完整与单轮的 W05 快照树哈希一致，完整性错误均为空。见[复核汇总](evidence/replay.json)。
- W04 的外层调度进程曾退出。最后两张图由原容器正常写完，核对 PNG 尾块后从各容器独立输出目录收回原图，继续标准封存。六张额外展示照在外层进程中断后也从容器的持久输出目录收回。发布的 15 张 PNG 全部做了分块 CRC 验证。W04 与 W05 的场景文件字节相同。
- [GLB 验证](evidence/glb.json) 覆盖十张内嵌 PNG 各自的 SHA-256、材质链接及导出网格。Blender 回读时会重置已连接贴图的底色插槽，建材时保留其默认回退色，同时按实际贴图字节核对。官方几何回读的双向采样距离 P95 约 0.001 mm。默认导入器会在隐藏的辅助集合中新建骨骼显示用 Icosphere，原始 GLB 中无此网格。独立重开使用 `disable_bone_shape=True`，检查 17 个角色网格和一套骨架。另在干净场景中对导入的头、尾骨分别施加 0.15 弧度局部 Z 轴旋转，实测网格最大位移 24.46 mm 和 56.63 mm。

## 复现

先按 [D1 环境说明](../../../README.md) 准备 `lwm-d1-blender:4.2.5`。以下命令从仓库根执行。运行目录须允许 Docker 绑定挂载。首次运行请使用全新输出路径。脚本复用仓库的只读根文件系统、禁网容器与官方封存程序。

```bash
export PYTHONPATH=.
G=tasks/d/d1/questions/d03/gold
RUN="$PWD/runs/d03-nacre"
mkdir -p "$PWD/runs"
python "$G/publish.py" "$RUN" --jobs 3
python "$G/publish.py" "$RUN" --gallery --jobs 2
python "$G/publish.py" "$RUN-prefix" --prefix-run "$RUN"
python -m tasks.d.d1.run replay "$RUN"
python "$G/host_check.py" "$RUN" "$RUN-host" --blender blender
blender -b --disable-autoexec --offline-mode --python-exit-code 1 \
  "$RUN/snapshots/5/scene/scene.blend" -P "$G/check_motion.py" -- "$RUN/motion.json"
blender -b --disable-autoexec --offline-mode --python-exit-code 1 \
  "$RUN/snapshots/4/scene/scene.blend" -P "$G/process.py" -- "$RUN/snapshots" "$RUN/process.png" 2560 48
python -m pytest -q "$G/test_gold.py" tests/test_creation.py
(cd "$G" && sha256sum -c SHA256SUMS)
```

宿主复核仅用于本次可信生成物，在独立目录使用相同的探针与计分器，只转换工作区和报告的文件路径。容器的正式回执独立保留。不同机器的渲染时间元数据和采样噪声可能不同，清单用于验证当前发布包。

### 内部归档

归档包括完整五轮封存、W05 单轮重放、四组对照和宿主复核证据。原始工作目录和额外棚拍未在该归档中重复打包。GitHub 保存可直接查看的成品、代码与验收记录。

- `/mnt/oss/CPU-DEV/results/d03-nacre-bf227b73/d03-seals.tar.zst`
- 106,911,639 字节
- SHA-256 `9fcd17edc18201c0caf42f0b176d921b27607f6ce50e97897961c43adb25d996`
