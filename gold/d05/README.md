# D05 · 柚子的窗台午睡

[题目](../../tasks/d/d1/questions/d05/) · [交互预览](yuzu.html) · [Blender 场景](scene/scene.blend) · [带动作的 GLB](exports/cat.glb) · [验收明细](validation/checks.csv) · [文件校验清单](manifest.json)

[![三花猫柚子蜷睡在午后的窗台，茶杯放在三本书上，青绿色软垫边绣着橘花](gallery/window.png)](gallery/window.png)

柚子把下巴搁到前爪上，尾尖从身后绕回来。正面看，奶油色的鼻梁把炭黑和柿橘两块脸颊分开。从上方看，脊背上的花纹是一颗歪着的小白心。点开下面的图片可以查看原尺寸。

| 睡脸和铜铃 | 背上的白心 | 卷尾和后颈 |
| --- | --- | --- |
| [![睡脸和铜铃](gallery/portrait.png)](gallery/portrait.png) | [![背上的白心](gallery/heart.png)](gallery/heart.png) | [![卷尾和后颈](gallery/sweep.png)](gallery/sweep.png) |

## 打开作品

- 下载 [yuzu.html](yuzu.html) 的原始文件，在支持 WebGL 2 和 gzip 解压的浏览器中打开。拖动旋转，滚轮或双指缩放，选「俯视」看花色，选「线框」看布线。按播放或拖进度条看耳尖和尾梢的动作。页内包含可下载的原始 GLB，全程离线。预览器使用实时布光和静止姿态的环境遮蔽，正式截图由 Cycles 输出。
- [scene.blend](scene/scene.blend) 包含可编辑的猫、窗台、针脚和橘花、金橘、书与茶杯、窗外树梢与屋顶、四台相机和日光。Blender 4.2.5 打开后，第一帧为中立态，播放范围为 1–97 帧，24 fps，首尾同姿。选中 Window 相机可拍摄上面的主图。其他三个相机使用方形画幅。
- [cat.glb](exports/cat.glb) 只带角色、配饰、骨架和一段四秒动作。角色由 17 个独立网格、25 根骨骼和 24 个材质构成。几何和材质均由脚本原创，没有外部贴图或模型依赖。道具与灯光在角色根节点外，不占猫的三角面预算。
- [yuzu_v1.blend](history/yuzu_v1.blend) 保留 W04 的造型和配饰，方便从材质与绑定之前继续创作。按 D05 工单制作白模、定尺寸、整理拓扑、拟合项圈与铃、展开 UV、绑定、拍摄并导出。这里额外保存了 W04 历史档案。

## 标准转台

从正面起每 45° 一张。八张均为 1024 × 1024 透明 PNG，由 D1 标准工具对封存的猫独立布光。四张窗台展示图另存，主图 1600 × 1200，三个细节机位各 1200 × 1200。

| 0° | 45° | 90° | 135° |
| --- | --- | --- | --- |
| [![0](previews/view-00.png)](previews/view-00.png) | [![45](previews/view-01.png)](previews/view-01.png) | [![90](previews/view-02.png)](previews/view-02.png) | [![135](previews/view-03.png)](previews/view-03.png) |
| **180°** | **225°** | **270°** | **315°** |
| [![180](previews/view-04.png)](previews/view-04.png) | [![225](previews/view-05.png)](previews/view-05.png) | [![270](previews/view-06.png)](previews/view-06.png) | [![315](previews/view-07.png)](previews/view-07.png) |

## 验收

原题使用 D1 的 D05 实例。材料版本 `cat-pipeline-en/1`，评分版本 `d1-score/1`，后端 b0，种子 17217。参考作品按八轮逐次制作，使用原评分器。此处记录的是脚本制作的金标准，未发起模型盲测。窗台美术和网页预览独立展示，不计入主分。

| 验收项 | 结果 | 证据 |
| --- | --- | --- |
| W01–W08 | **100 / 100**，21 项计分、39 项含过程追踪全部通过，retention_auc 1.00 | [总分](validation/grade.json) · [逐项](validation/checks.csv) · [每轮](validation/per_window_metrics.csv) |
| 分项 | 造型与编辑 70.2，视觉交付 9，约定保持 10，交换格式 10.8 | [原始 Blender 测量](review/blender/) |
| 体量与落地 | 头身长 495.222 mm，肩高 277.265 mm，四爪落地偏差均为 0，朝向 −Y | [终稿](review/blender/08-scene.json) |
| 花色与几何 | 2,944 / 3,000 三角面，躯干各材质左右面积差绝对值之和占 24.86%。封闭、法线一致、平面着色 | [资产与八轮封存哈希](validation/asset.json) |
| 绑定与接触 | 97 帧逐帧检查。头和尾的最大受测位移约 13.60 和 25.93 mm。未检出单网格自交或项圈、扣环、铃铛侵入其他部件。连接处和下巴靠爪的接触另列 | [接触记录](validation/sweep.json) |
| UV 与往返 | 全部 2,944 个三角面 UV 无翻面、无面积重叠。重开后逐顶点映射，97 帧最大位置误差 0.000335 mm 以内，三角面绕序和材质分配相同 | [独立几何复核](validation/motion.json) · [重开](validation/roundtrip.json) |
| 历史与交付图 | W04 历史文件到 W08 哈希相同，重开测量一致。W07 和 W08 工程相同，另起进程重绘转台，八图 RGBA 各有 0 个差异像素 | [档案](validation/archive.json) · [图片](validation/views.json) |
| 宿主 / 断网重放 | 100.00 / 100.00，差 0.00，检查表和十份测量记录的规范化哈希均相同 | [重放](validation/parity.json) |
| 从 W07 单独完成 W08 | 补发 W01 后单独交付 20.8 / 20.8，连续交付同分，GLB 逐字节相同。D05 的记忆复核在 W08，W06 负责骨骼 | [成对检查](validation/paired.json) |
| 原题对照 | reference 100，blank 0，floating-or-clipping 87.9，flat-card-shortcut 0 | [对照扣分项](validation/controls.json) |

### 交换格式的边界

[glTF Validator](validation/gltf-validator.json) 报告 0 个错误。17 条 `NODE_SKINNED_MESH_NON_ROOT` 提醒对应题目要求的角色层级。移动整只猫时请同时变换骨架和网格，避免仅移动蒙皮网格的父节点。50 条未使用 UV 的信息对应纯色材质保留的可绘制 UV。Blender 默认导入会在 `glTF_not_exported` 集合内生成骨骼控件 Icosphere。关闭骨骼形状生成再重开，场景内额外网格为 0。

原评分器在两次面采样点云上计算的第 95 百分位距离约为 23 mm。GLB 按材质拆分顶点，三角面顺序也会改变。为直接检查几何，另按部件匹配静止顶点，将分裂顶点映射回原网格，核对三角面、UV 与全部动画帧。两个测量结果分别保留。

## 复现

在仓库根目录执行。需要 Python 3.11、Pillow、Shapely、pytest 和仓库依赖，以及能够挂载运行目录的 Linux AMD64 Docker。提前按 [D1 说明](../../tasks/d/d1/README.md) 准备 `lwm-d1-blender:4.2.5`。构建脚本将镜像固定到本地 ID，评测和渲染使用断网容器。本次实测在 PAI 管理的 Docker 上使用仓内 [权限适配器](../../scripts/variance_docker.py)，保留断网、只读根文件系统和进程权限限制。

```sh
set -eu
work="$(mktemp -d "$PWD/d05-local-build.XXXXXXXX")"
python -m gold.d05.build "$work/d05-final" --jobs 4
python -m gold.d05.build "$work/d05-isolated" --prefix-run "$work/d05-final"
for c in reference blank floating-or-clipping flat-card-shortcut
do
  python -m tasks.d.d1.questions control d05 "$work/d05-base-$c" --control "$c" --images
done
python -m gold.d05.verify "$work/d05-final" "$work/d05-release" \
  --isolated "$work/d05-isolated" --control-prefix "$work/d05-base-"
python -m gold.d05.build "$work/d05-final" --gallery "$work/d05-release/gallery" --jobs 4
python -m gold.d05.viewer "$work/d05-final" "$work/d05-release/yuzu.html"
python -m gold.d05.verify "$work/d05-final" "$work/d05-release" --inventory
python -m pytest -q tests/test_creation.py tests/test_d05_gold.py
```

最后一行核验仓内交付物。独立运行 [verify.py](verify.py) 会重新检查封存、GLB、UV、动作、历史、图像和原题评分。不同运行的保存时间、容器版本、PNG 元数据或硬件可以影响文件哈希。验收以同一次封存为基准，发布包的实际 SHA-256 见 [manifest.json](manifest.json)。

## 大文件留存

以下两份过程档案单独保存在项目 OSS，均已回读校验。提交只包含可公开的作品、源代码与核验数据。复现不需要访问 OSS。

| 内容 | 绝对路径 | 字节 | SHA-256 |
| --- | --- | ---: | --- |
| 八轮原始封存和独立 W08 | `/mnt/oss/CPU-DEV/results/d05-calico-20261213-0427/d05-seals.tar.zst` | 30678219 | `9eff89351c3f39f3311f1bbc510fe847fc176f1e5b435787d8e6475cd91276f0` |
| 原题四组对照 | `/mnt/oss/CPU-DEV/work/d05-calico-gold/d05-calico-20261213-0427/d05-controls.tar.zst` | 22206680 | `b125947ed09ab56fc41308cbca5f01b2b6eb1786870c9c12fd5861f920222192` |
