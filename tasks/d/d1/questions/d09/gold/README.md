# D09 · 夜展巡检员 Nox

闭馆后，Nox 听到展柜旁传来动静。它先向左探听，随后转头锁定声源，耳廓单独调整角度，尾尖的琥珀灯在身侧划出一道小弧线。前爪始终留在原位。

[Blender 工程](scene/scene.blend) · [带绑定和动作的 GLB](exports/cat.glb) · [循环动作](motion/perimeter.webp) · [八向标准图](previews/) · [九张展示原图](prints/) · [评分与验证](validation/)

![夜展巡检员](prints/nightwatch.png)

| 巡检动作，2.5 秒循环 | 第 31 帧，转头追踪 |
|---|---|
| ![巡检循环](motion/perimeter.webp) | ![锁定声源](prints/acquired.png) |
| **虹膜、胡须与铜铃** | **后脑传感器与脊背检修盖** |
| ![猫眼与铜铃](prints/portrait.png) | ![背面](prints/back.png) |
| **正面** | **分节尾巴与髋部转轴** |
| ![全身正面](prints/front.png) | ![侧面](prints/profile.png) |

![俯视图](prints/overhead.png)

## 打开工程

用 Blender 4.2.5 打开 [scene.blend](scene/scene.blend)。世界坐标以米为单位，Z 向上，角色面向 −Y。场景保留展台、环形刻度、相机和六盏棚灯。第 1 帧是中立姿势，第 31 帧处于转头姿势，第 61 帧回到第 1 帧。以 24 fps 播放时间线即可查看动作 `N09 | Perimeter sweep`。循环预览取前 60 帧，每帧直接由 Cycles 渲染。

- 体型按 [D09 委托](../question.json) 的燕尾服黑猫设计。白胸与白爪用陶瓷材质表现，配分片黑甲、铜项圈、独立吊环与铃铛。头部由截面形成眼窝、颧骨、口鼻和下颌。虹膜有放射纹和开口刻度，额甲、髋部和护胫上的编号由同一组线段生成。
- `cat__root` 下有 46 个闭合网格、33 根骨骼，渲染三角面共 7,848 个，上限 8,000。肩高 0.316 m，头身长 0.424154 m。角色的 43 种材质包括金属度 0.94 的黑甲、强度 2.10 的躯干导光带和强度 1.15 的猫眼。15 张 UV 贴图全部由 [paint.py](src/paint.py) 生成，内嵌于工程和 GLB，未使用外部角色资产或参考图。
- [GLB](exports/cat.glb) 仅带猫、配饰、骨架与动作。查看器需要支持 `KHR_materials_emissive_strength` 才能正确还原高亮发光。查看器的光照与色彩管理也会影响外观。

| 工程原作 | 空场景重新导入 GLB，重建相同机位和灯光 |
|---|---|
| ![Blender 原作](prints/neutral.png) | ![GLB 复现](prints/glb.png) |

在上面两幅 1024 像素的图中，取左上角 (160, 80) 起的 704 × 840 像素区域。按 0–255 色阶，红、绿、蓝三通道的平均绝对差分别为 0.0187、0.0186、0.0211。该对比使用相同的 Blender 环境和布光。

## 八向交付

以下为标准转台的原始 PNG。宿主隐藏自建布景，使用统一白光和透明背景，从正面起逐次旋转 45°，共八次独立调用。上方展示图使用自建展厅，采样上限为 64。两组原图均为 1024 × 1024 像素。

| 0° | 45° | 90° | 135° |
|---|---|---|---|
| ![正](previews/view-00.png) | ![右前](previews/view-01.png) | ![右侧](previews/view-02.png) | ![右后](previews/view-03.png) |
| **180°** | **225°** | **270°** | **315°** |
| ![后](previews/view-04.png) | ![左后](previews/view-05.png) | ![左侧](previews/view-06.png) | ![左前](previews/view-07.png) |

## 八轮验收

本作走 D1 的 `b0` 手工编排流程。每轮从原题工单进入，使用离线工具处理同一份工程，随即封存快照并验收。使用仓库原版 `d1-score/1` 评分，21 个计分项全部通过，八轮均无回退，`retention_auc` 为 1.0。

| 工序 | 验收内容 | 得分 |
|---|---|---:|
| W01 | 白模、四足与躯干体积 | 10.8 |
| W02 | 朝向、落地和尺寸 | 9.0 |
| W03 | 闭合、法线与面数 | 10.8 |
| W04 | 品种特征、坐姿和项圈铃铛 | 14.4 |
| W05 | UV、独立材质及金属发光 | 10.8 |
| W06 | 绑定与头尾变形 | 14.4 |
| W07 | 摄影棚和八张标准图 | 9.0 |
| W08 | 规格保持 10 分与 GLB 往返 10.8 分 | 20.8 |
| **总分** | **几何和可编辑性 70.2，视觉交付 9.0，委托保持 10.0，交换格式 10.8** | **100.0** |

[原始成绩](validation/original.json) · [逐项结果](validation/original.csv) · [工具回执摘要](validation/tools.csv) · [封存哈希和单轮复验](validation/windows.json) · [断网重放](validation/final.json)

[build.py](build.py) 可重新生成封存时的 17 次工具请求。归档测试逐条核对请求参数的 SHA-256。W06 从 W05 恢复，实得 14.4/14.4。W08 从 W07 恢复，实得 20.8/20.8。两个单轮作业分别核对动作记录和 GLB 的 SHA-256，均与完整流程相同。单轮成绩按 `scope_complete` 和已执行工序分值报告，不计作完整八轮提交。

### 额外几何与导出检查

[接合与变形检查](validation/fit.json) 逐帧核对所有分件的连接、网格自交、配饰与主体的碰撞、四爪支撑以及 20 块面板的接缝。允许装配时已存在的壳体拼接和五金接触。针对打样中出现的护胫编号被腿壳遮挡，检查细化到相交三角面的材质，限制接触位置落在面板底座上。61 帧未检出异常，爪底最大偏差为 0.000004 mm。项圈和铃铛顶点至躯干表面的最小距离分别为 2.445 和 0.581 mm。

[逐帧重开检查](validation/continuity.json) 分别加载工程和 GLB，在第 1 至 61 帧比较同一分件两侧的最近顶点，最大距离为 0.0006232 mm。152 个“分件与材质”组合的三角面数逐一相等，UV 点集最大双向距离约为 2.98 × 10⁻⁸。原版评分器另按表面抽样点云比较几何，采样距离和顶点距离不能混用。

[材质反例](validation/negatives.json) 只操作临时副本。在导出文件里关闭 `Pulse`，发光保持检查失败。单独把 `Basalt` 的金属度改成 0.10，材质检查失败。两次的网格和骨架检查仍通过。原版 Blender 导入器会生成名为 `Icosphere` 的骨骼显示物。GLB 网格表以及关闭该显示功能后重开的场景均只有 46 个角色网格。D09 的官方分数没有受此显示物影响。

### 标定对照与独立重放

每组提交都由宿主按窗口评分，再在一个单独的 `--network none` 容器中读取同一组封存快照，重新调用原版 `grade.evaluate` 与 Blender 检查程序。容器只读挂载任务代码、清单和快照。五组成绩的分项、CSV 哈希及 Blender 证据摘要全部一致。

| 提交 | 宿主 | 断网重放 | 分差 |
|---|---:|---:|---:|
| [Nox 金标准](validation/final.json) | 100.0 | 100.0 | 0.00 |
| [reference](validation/reference.json) | 100.0 | 100.0 | 0.00 |
| [blank](validation/blank.json) | 0.0 | 0.0 | 0.00 |
| [flat-card-shortcut](validation/flat-card-shortcut.json) | 0.0 | 0.0 | 0.00 |
| [floating-or-clipping](validation/floating-or-clipping.json) | 87.9 | 87.9 | 0.00 |

悬浮反例将整只猫抬高 30 mm，失去落地、原点、姿态与终稿保持分。新增材质反例用于独立诊断，未改动原题的检查项、权重或对照。

## 复现

从仓库根目录按 [D1 环境说明](../../../README.md) 准备 `lwm-d1-blender:4.2.5`。本次使用 Linux、Python 3.11、Pillow 11.1、FFmpeg 和 libwebp。Blender 自带 NumPy。PAI 托管 Docker 使用仓库的 [variance_docker.py](../../../../../../scripts/variance_docker.py) 适配器，普通 Docker 可直接执行。

```sh
export PYTHONPATH="$PWD"
gold=tasks/d/d1/questions/d09/gold
(cd "$gold" && sha256sum -c SHA256SUMS)
D09_VERIFY_BLENDER=1 python "$gold/test_archive.py" -v
bash "$gold/rebuild.sh" runs/d09-nocturne
```

[rebuild.sh](rebuild.sh) 需要一个全新目录。建模、封存、原版评分、单轮复验、对照与重放完成后，将工程、GLB、PNG、WebP 及验证记录放入 `runs/d09-nocturne/release/`。可用环境变量 `D09_JOBS` 设置展示图和循环预览的并发数，默认 1。工程、渲染图及复现记录的文件头或时间戳可能因重建而变化。[SHA256SUMS](SHA256SUMS) 针对本次实际发布文件。

[构建网格](src/sculpt.py) · [生成贴图](src/paint.py) · [绑定与导出](src/rig.py) · [展厅布光](src/studio.py) · [动作复验](src/fit.py) · [重放评分](replay.py) · [渲染展示图](portfolio.py) · [制作循环](motion.py)

## 完整证据留存

Git 保存可重建源码、成品、逐项表和精简回执。完整轨迹、八轮现场快照、两个单轮恢复作业、四组对照和独立验证记录保存在以下 OSS 对象。交付时已从挂载点读回并比对原文件。

| 记录 | 值 |
|---|---|
| 路径 | `/mnt/oss/CPU-DEV/results/d09-nightwatch-gold-20261213/d09-evidence.tar.gz` |
| 字节数 | 81,340,967 |
| SHA-256 | `bbd18944aa82b6737fbc65782dc5a92dba7708d220ba2535e7f5ac69d95f119c` |
| 原始验收基线 | `9dd0c7b6552a32dc9cf458afdc51f42429865eb8` |
| 发布前共享框架基线 | `d6a32cbb2047170a156b913016edb3242fce42c0` |

发布前同步了共享框架对计分维度分摊的改动，D09 工单和评分规则没有变。再次重放金标准和四组对照，五份重放报告与原始基线的文件逐字节一致。
