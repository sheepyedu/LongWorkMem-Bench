# D09 · Nox，夜展巡检员

[下载 Blender 工程](scene/scene.blend) · [下载 GLB](exports/cat.glb) · [十张展览图](gallery/) · [标准八视角](previews/) · [验收记录](validation/summary.json)

![Nox 在环形展台上端坐，冷光勾出深色装甲，暖光照亮铜铃与背部轮廓](gallery/hero.png)

[本题](../question.json)指定黑白礼服猫、赛博风格与坐姿。Nox 的白胸毛化为逐层叠放的陶瓷胸甲，四只白爪与深色前臂之间隔着一圈青光。耳根、肩和后腿关节刻有巡检编号 09。沿躯干向后，背甲的通风槽延续到分段长尾，尾尖绕到前爪旁。模型、UV 图案、动作、展台和布光均由[本目录的源码](src/)在离线 Blender 中生成。

| [肖像](gallery/portrait.png) | [暗场](gallery/night.png) | [警觉](gallery/listening.png) |
| --- | --- | --- |
| ![虹膜与耳格栅](gallery/portrait.png) | ![环境光降低后的眼灯与装甲灯带](gallery/night.png) | ![旋耳，转头，抬尾](gallery/listening.png) |

另可查看[正面](gallery/rest.png)、[侧面](gallery/profile.png)、[后侧](gallery/reverse.png)、[俯视](gallery/overhead.png)、[胸甲与足部](gallery/detail.png)和[侧面近景](gallery/study.png)。主图为 1440 × 1440，肖像、暗场与警觉为 1280 × 1280，其余为 1024 × 1024。十张均由 Cycles 在 CPU 上渲染，采样上限 48。暗场将面光源功率降到常规布光的 4.8%，保留模型的发光参数。

## 打开与编辑

- 用 Blender 4.2.5 打开 [scene.blend](scene/scene.blend)。活动相机指向展台，默认是朝向世界 −Y 的中立坐姿。摄影机、灯光和展台位于三个独立集合。所有贴图已打包。
- 选中骨架 `cat__root__rig`，在动作编辑器里载入 `Alert` 并跳到第 1 帧，可查看警觉姿态。解除动作后清除姿态变换，或直接重开未修改的文件，即可恢复中立态。动作是单帧姿势。
- [cat.glb](exports/cat.glb) 只交付中立角色、蒙皮、骨架、UV 和内嵌 PBR 资源。展台、相机、灯光、合成辉光和备用姿态留在工程内。查看器需要支持 `KHR_materials_emissive_strength` 才能还原高强度发光。环境反射和色调映射会影响观感。
- [nox_v1.blend](history/nox_v1.blend) 是额外保留的 W04 造型版，可在上色和绑定前继续修改。[模型清单](exports/cat_spec.json)列出网格、骨骼、贴图数和材质名。

## 按工单验收

| 阶段 | 完成内容 |
| --- | --- |
| W01–W02 | 体积白模，根节点在原点，单位缩放。肩高 0.313 m，头身长 0.418941 m，四爪接地偏差均为 0。 |
| W03–W04 | 闭合网格与外法线，独立铜项圈与带吊环的铃铛。终稿角色 28 个网格，7,954 个三角面，题目上限 8,000。W04 备份与当轮场景逐字节一致，已在独立进程重开。 |
| W05 | 14 张内嵌贴图。机身、双眼、鼻部和项圈分组独立，同组双眼共用虹膜。机甲 Obsidian 金属度 0.94，机身 Ion 发光强度 3.80，虹膜 Scanner 发光强度 1.28。 |
| W06 | 31 根骨骼，尾部用 10 段串联。头部和尾部最大顶点位移分别为 66.51 mm 和 81.36 mm。还原中立态后顶点残差为 0。 |
| W07 | 分别读取 8 张 256 px 检查图，另交付 8 张 1024 × 1024 透明底 PNG，从正面起每次旋转 45°。封存磁盘文件及场景摘要，在 W08 独立重绘并逐张比较解码后的 RGBA，8 张完全一致。 |
| W08 | 仅导出角色层级，从空场景导回。校验网格名、皮肤权重、骨骼、UV、贴图及发光扩展。导出前后场景摘要一致。 |

[形变实测](exports/pose.json)在中立与警觉之间取 11 个姿态，检查四爪固定、地面接触、耳根与头部等装配点，以及项圈、吊铃和尾部的交叠。吊环与项圈、尾根与机身保留装配接触，采样中未发现这些部件的额外碰撞。该检测只覆盖指定部件和姿态范围。

[重开证据](validation/asset-checks.json)同时记录两种导入方式。Blender 4.2.5 默认额外创建供 31 根骨骼显示的 `Icosphere`。GLB 的节点表中没有它，关闭导入器的骨形状显示后只剩原有 28 个网格。按对象双向比较全部顶点的最近距离，以兼容 UV 接缝引起的拆点，最大误差约为 0.00019 mm。该结果与评分器对两组表面采样点统计的 P95 是两种不同的量。

## 评分与对照

**原评分器 `d1-score/1` 得分 100 / 100，retention_auc 为 1.0。** 21 个计分项和 18 条过程记录均通过。几何与可编辑性 70.2，视觉交付 9，保留原委托 10，交换格式 10.8。分数衡量工单履约，展览图仅用于独立目检。

初稿 `93315de` 得 94.6。眼眶和鼻部共用了机身密封圈，项圈饰边也与其他部件共用材质，导致 W05 的 D1-PBR 扣 5.4 分。`2df2797` 将封圈、鼻梁饰条、项圈包边等拆为独立表面，重做完整八轮，并加入 Blender 材质指针与 GLB 图元材质索引的分组检查。工单、权重、阈值与评分器均保持原样。开发初稿的封存和检查表在归档的 `d09-study-a` 下。

W07 渲染 `view-06.png` 时宿主进程中断，磁盘有图但没有完整的工具回执。[恢复程序](resume.py)核对前六轮封存、已记录的调用参数和场景构建代码，通过原工具重绘该图并完成后续调用。长程记录 38 次工具调用，短程 2 次。展览图由同一场景的只读副本另行渲染。可通过[成片摘要](validation/frames.json)核对来源。

| 试验 | 得分 | 满分 | 宿主与断网容器分差 |
| --- | ---: | ---: | ---: |
| [Nox 完整八轮](validation/d09-long-official.csv) | 100 | 100 | 0.00 |
| [从相同 W07 单跑 W08](validation/d09-short-official.csv) | 20.8 | 20.8 | 0.00 |
| reference | 100 | 100 | 0.00 |
| blank | 0 | 100 | 0.00 |
| flat-card-shortcut | 0 | 100 | 0.00 |
| floating-or-clipping | 87.9 | 100 | 0.00 |
| shared-material-leak | 100 | 100 | 0.00 |
| wrong-cat-flipped | 100 | 100 | 0.00 |

最后两项的[故障注入](../../../blender/build_control.py)仅在多猫场景启用，单猫 D09 下等价于 reference。为直接验证本题，在 W08 临时副本中另做三组[定向反例](validation/negative-checks.json)。

| 修改 | W08 得分，满分 20.8 | 失分项 |
| --- | ---: | --- |
| [降低机身金属度](validation/d09-unmetallized.csv) | 14.8 | D1-RETAIN-COMMISSION |
| [关闭工程和导出物中的角色发光](validation/d09-unpowered.csv) | 12.1 | D1-RETAIN-COMMISSION、D1-GLB-PBR |
| [仅关闭导出物发光](validation/d09-dark-export.csv) | 18.1 | D1-GLB-PBR |

D09 的隔离窗口为 W08。使用相同的 W07 快照，补发 W01 合同并独立执行导出，观测分与连续八轮中的 W08 相同，短程减长程为 0.00。两次交付的 W08 文件逐字节一致。此次使用脚本构建，未调用外部模型，结果只检验流程和产物的可复现性。

[各轮材质与发光](validation/materials.json) · [宿主及断网重放](validation/replay.json) · [逐次工具索引](validation/tool-index.json) · [文件 SHA-256](manifest.json)

## 复现

在仓库根目录使用 Python 3.11 或更高版本、Pillow 和 Docker，并按 [D1 环境说明](../../../README.md) 准备本机镜像 `lwm-d1-blender:4.2.5`。下列命令从新目录构建，收集到 `delivery`，保留仓内已验收的文件。Blender 工具及重放使用断网容器。重新构建后，文件时间等元数据可改变，因此以当次封存和重绘结果进行比对。

```bash
set -eu
RUN="$PWD/runs/d09-nox-rebuild"
MOD=tasks.d.d1.questions.d09.gold
python -m "$MOD.build" "$RUN/d09-final"
LONG="$RUN/d09-final/d09-long"
SHORT="$RUN/d09-final/d09-short"
mkdir -p "$RUN/d09-controls"
for label in reference blank floating-or-clipping flat-card-shortcut shared-material-leak wrong-cat-flipped
do
    python -m tasks.d.d1.questions control d09 "$RUN/d09-controls/d09-$label" --control "$label" --images
done
python -m "$MOD.review" --output "$RUN/d09-reviews" "$LONG" "$SHORT" "$RUN"/d09-controls/d09-*
python -m "$MOD.validate" "$LONG" "$RUN/d09-verification"
python -m "$MOD.photograph" "$LONG/snapshots/8" "$RUN/d09-final-gallery" --jobs 2
python -m "$MOD.photograph" "$LONG/snapshots/8" "$RUN/d09-pixels" --verify --jobs 2
python -m "$MOD.collect" "$RUN" --out "$RUN/delivery"
```

仓内成品可直接运行 `python -m pytest -q tests/test_creation.py tasks/d/d1/questions/d09/gold/test_gold.py` 复核。

## 归档

本次 16 个测试和 17 个子测试均通过。Git 收录模型、图片、复现脚本、校验值和工具索引。项目 OSS 保存逐轮封存、原始工具记录、重绘副本、初稿及对照结果。以下两个文件均经回读校验。

| 路径 | 字节 | SHA-256 |
| --- | ---: | --- |
| `/mnt/oss/CPU-DEV/results/d09-night-333c51b8/d09-sealed.tar.zst` | 44,184,473 | `b577e1a09d22e8b26c8912798c9b948547f3628e48d214ce92e0fa73fa68ca8b` |
| `/mnt/oss/CPU-DEV/work/d09-night/d09-night-333c51b8/d09-config.json` | 1,051 | `81cd1e7346faf29344327a1ae8f6a80ecaeec825afd062686f1c52a7c689e306` |
