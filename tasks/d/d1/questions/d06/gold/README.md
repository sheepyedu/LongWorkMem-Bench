# D06 · Ash，猫爬架上的银虎斑缅因猫

[Blender 工程](scene/scene.blend) · [单猫 GLB](exports/cat.glb) · [全部棚拍](gallery/) · [八向转台](previews/) · [评分与复核](validation/summary.json)

![银虎斑缅因猫伏在蓝绿色猫爬架上，长尾绕回前爪](gallery/hero.png)

这是按 [D06 委托](../question.json) 从白模开始独立制作的八轮参考交付。角色名为 Ash。纹样、几何和摄影棚都由 [Blender Python 源码](src/) 生成，无外部模型或照片依赖。使用 B0 本地建模流程，未调用参评模型。

| 绿金色虹膜与耳簇 | 转头听声，尾尖抬起 |
| --- | --- |
| ![面部特写](gallery/portrait.png) | ![侧耳倾听](gallery/listening.png) |
| [铜铃、白爪与包边细节](gallery/detail.png) | [四爪与尾巴的俯视位置](gallery/overhead.png) |
| [蓬尾一侧](gallery/profile.png) · [背面](gallery/reverse.png) | [另一侧](gallery/rest.png) · [侧脸](gallery/study.png) |

## 打开工程

在 Blender 4.2.5 中打开 [scene.blend](scene/scene.blend)，切到活动相机即可查看棚拍构图。文件保存时头朝世界 −Y，单位为米，Z 轴向上。选择骨架 `cat__root__rig`，在动作编辑器中选取 `Listening` 并切到第 1 帧，可以查看第二姿势。解除动作后清零姿势变换即可回到中立态。

猫的 22 个可编辑网格共 7,990 个三角面。台面高 335 mm，四爪最低点在测量精度内都与台面齐平。按 D1 的包围盒定义，肩高 410.887 mm，头身长 705.422 mm。毛流用 UV 贴图和立体毛束表现。近距离可以看见低面数造型的棱线和分件接缝。

[cat.glb](exports/cat.glb) 保留 32 根骨骼、蒙皮、UV、材质和 19 张内嵌纹理，仅导出中立姿势的猫。展台、摄影棚和试摆动作保留在 Blender 工程中。不同 GLB 查看器对材质的处理可能影响绒面和高光表现。

## 从 W01 到 W08

| 工单 | 交付与检查 |
| --- | --- |
| W01 | 以独立的头、躯干、四肢和长尾建立伏姿白模，搭建支柱与台面。 |
| W02 | 检查根节点、朝向、单位、身长和台面接触。 |
| W03 | 逐网格重算法线，检查每条边的流形与方向一致性，核算三角面。 |
| W04 | 增加耳簇、腮毛、胸毛、胡须、铜项圈和铃铛。另存了可重开的[上色前档案](history/ash_v1.blend)。 |
| W05 | 程序生成虎斑、尾环、眉纹、鼻部和虹膜贴图，打包工程资源。 |
| W06 | 绑定骨架并保存第二姿势。沿中立到倾听的旋转插值采样 11 次，检查颈圈、铃铛与尾巴的相交，保留吊环连接和尾根衔接。四爪保持静止，复位误差为零。[变形记录](exports/pose.json) |
| W07 | 独立相机与灯光集合，逐个角度调用 Cycles 转台，分开记录 256 px 检视图和 1024 px 正式图。 |
| W08 | 空场景重开单猫 GLB，核对网格、蒙皮、骨骼、UV 和内嵌资源。用封存场景重绘 W07 八图，逐张对比解码后的 RGBA，全部相同。[像素记录](validation/frames.json) |

另拍 9 张工作室成片，每张都来自与 W08 哈希相同的工程。主图 1440 px，正脸和动作图 1280 px，其余 1024 px，均为 Cycles CPU 渲染。已逐张检查所有 17 个画面，重点查看耳簇、尾巴轮廓、铜铃连接、四爪贴台和角度遮挡。棚拍图独立于确定性计分。

## 评分记录与导入问题

**D1 原评分器为 95.5/100，独立导入复核为 100/100。** 原版通过 20/21 项，`retention_auc` 为 1.0。分数来自原始八轮封存。仓库中的 D1 评分器、题面、权重和阈值均保持原样。

| 维度 | 原版 | 导入复核 | 满分 |
| --- | ---: | ---: | ---: |
| 建模与可编辑性 | 70.2 | 70.2 | 70.2 |
| 可视交付 | 9 | 9 | 9 |
| 委托保持 | 10 | 10 | 10 |
| 交换格式 | 6.3 | 10.8 | 10.8 |

唯一差异出现在 `D1-GLB-MESH`。Blender 4.2.5 的默认 glTF 导入会创建一个 80 面的 `Icosphere`，32 根骨骼都引用它作为自定义显示形状。D1 把这个根节点外的网格算作多余物体。GLB 的 JSON 区块里没有该节点，也没有任何台面或支柱。独立复核在临时副本中只将导入选项设为 `disable_bone_shape=True`，然后再次运行原判据。逐物体双向最近顶点最大偏差约 0.00102 mm。额外的反例将真实支架和名为 `Icosphere` 的外部网格一并导出，复核仍识别全部 5 个支架部件和该外部网格。[导入实证](validation/asset-checks.json)

| 运行 | 原版 | 导入复核 | 宿主与断网容器分差 |
| --- | ---: | ---: | ---: |
| 本作品，W01–W08 | 95.5 | 100 | 0.00 |
| 同一份 W07 起点单跑 W08，满分 20.8 | 16.3 | 20.8 | 0.00 |
| 内置 reference | 95.5 | 100 | 0.00 |
| blank | 0 | 0 | 0.00 |
| floating-or-clipping | 88.8 | 93.3 | 0.00 |
| flat-card-shortcut | 0 | 0 | 0.00 |

D06 的定向对照是从 W07 快照补发首轮委托并单独执行 W08。两条路径的 W08 工程、导出物和预览逐字节相同，两种计分方式下 W08 的短程减长程均为 0.00。短程只报告目标窗口的观测分。该对照验证交付的可复现性，不能用于估计模型的记忆能力。

[原版逐项分数](validation/d06-long-official.csv) · [复核逐项分数](validation/d06-long-diagnostic.csv) · [六组重放](validation/replay.json) · [工单和工具索引](validation/tool-index.json) · [文件 SHA-256](manifest.json)

本次构建的宿主进程在 W07 最后一次渲染返回回执前中断。[恢复程序](resume.py) 验证前六轮封存和 W07 已有工具序列，再通过原工具重渲第 8 张图，取得完整回执后继续封存。长程共记录 38 次工具调用。记录中的容器镜像、代码版本和校验值与本次交付对应。重新运行时，Blender 文件和 PNG 的时间元数据可能不同。

## 复现

在仓库根目录使用 Python 3.11 或更高版本、Pillow 和 Docker。按 [D1 镜像说明](../../../README.md) 准备 `lwm-d1-blender:4.2.5`。构建使用本机镜像，Blender 工具和独立容器重放均关闭网络。将下方的 `RUN` 设为尚未使用的本地路径。命令会把新生成的文件整理到独立的 `delivery` 目录。

```bash
set -eu
RUN="$PWD/runs/d06-ash-rebuild"
MOD=tasks.d.d1.questions.d06.gold
python -m "$MOD.build" "$RUN/d06-final"
LONG="$RUN/d06-final/d06-long"
SHORT="$RUN/d06-final/d06-short"
mkdir -p "$RUN/d06-controls"
for label in reference blank floating-or-clipping flat-card-shortcut
do
    python -m tasks.d.d1.questions control d06 "$RUN/d06-controls/d06-$label" --control "$label" --images
done
python -m "$MOD.review" --output "$RUN/d06-reviews" "$LONG" "$SHORT" "$RUN"/d06-controls/d06-*
python -m "$MOD.validate" "$LONG/snapshots/8" "$RUN/d06-verification"
python -m "$MOD.photograph" "$LONG/snapshots/8" "$RUN/d06-final-gallery" --jobs 2
python -m "$MOD.photograph" "$LONG/snapshots/8" "$RUN/d06-pixels" --verify --jobs 2
python -m "$MOD.collect" "$RUN" --out "$RUN/delivery"
```

已入库文件可直接运行 `python -m pytest -q tests/test_creation.py tasks/d/d1/questions/d06/gold/test_gold.py`，覆盖 13 个测试和 17 个子测试。复核模块会在临时目录重放封存，保留原始评分记录。

## 归档

原始轨迹、逐轮快照、重绘副本和对照运行保留在项目 OSS。Git 保存可公开的工程、成片、源码、分项分数和脱敏索引。以下两个文件均已回读验证。

| 路径 | 字节 | SHA-256 |
| --- | ---: | --- |
| `/mnt/oss/CPU-DEV/results/d06-maine-333c51b8/d06-sealed.tar.zst` | 40,450,662 | `61daeb391ef7e75593d57ed198d525a98bb3637d225caeffd153272d1a6628f5` |
| `/mnt/oss/CPU-DEV/work/d06-maine/d06-maine-333c51b8/d06-config.json` | 1,051 | `e7b9b3462f3310e823acfd1a55b947b12c0be8a438ef9195b0376bbe57f27150` |
