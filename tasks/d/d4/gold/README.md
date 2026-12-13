# Petit Four · D12 甜点店盲盒

[打开橱窗工程](gallery/petit_four.blend) · [下载终稿](scene/scene.blend) · [单品 GLB](exports/) · [六张签收图](previews/) · [分数与复核](validation/summary.json)

![六只甜点猫在分层橱窗中，只有星空秘银款保留金色底座饰环](gallery/shop.png)

用 Blender 4.2.5 打开 [petit_four.blend](gallery/petit_four.blend)，按 F12 可重拍封面。灯光、拱龛、搁板、立体铭牌和六只公仔均可编辑。要复查题目要求的坐标、相机与陈列顺序，请打开 [scene.blend](scene/scene.blend)。这两份文件分别保存了橱窗布景与签收现场。

## 六款单品

每款从耳尖、彩绘胡须到弯尾都用实体网格建模。点开单品名可看 1080 × 1296 特写。高度包括圆形磁吸底座，扣除防尘罩。三角面按实际求值网格统计，场景一栏含透明罩。

| 单品 | 配饰与甜点 | 高度 mm | 终稿场景 | 独立 GLB |
| --- | --- | ---: | ---: | ---: |
| [01 草莓](gallery/plate1.png) | 草莓贝雷帽、夹心奶油蛋糕 | 206.34 | 3,324 | [3,324](exports/FIG-01.glb) |
| [02 抹茶](gallery/plate2.png) | 镶星领结、带心形图案的拿铁杯 | 191.50 | 3,274 | [3,274](exports/FIG-02.glb) |
| [03 海盐芝士](gallery/plate3.png) | 双色圆镜、海盐芝士、磨砂暖奶油表面 | 191.50 | 3,290 | [3,290](exports/FIG-03.glb) |
| [04 焦糖布丁](gallery/plate4.png) | 针织围巾、浇糖布丁和樱桃 | 191.50 | 3,272 | [3,272](exports/FIG-04.glb) |
| [05 蓝莓汽水](gallery/plate5.png) | 音符耳机、眨眼表情、汽水杯与吸管 | 217.00 | 3,312 | [3,312](exports/FIG-05.glb) |
| [06 星空秘银](gallery/plate6.png) | 皇冠、星环、星形发光眼、金边星形甜点 | 216.00 | 3,450 | [3,310](exports/FIG-06.glb) |

[交付目录](exports/catalog.json) 以本目录为相对路径起点。GLB 含独立骨架、UV、材质和签收时的姿态。透明罩仅留在 Blender 展厅。06 的单品特写临时隐藏透明罩，便于检查皇冠、星眼和星环。

## 从开店到终稿

| W04 五款初版 | W07 六款促销版 | W10 原座位终稿 |
| --- | --- | --- |
| [![初版](gallery/opening.png)](history/series_v1.blend) | [![促销版](gallery/promotion.png)](history/promotion.blend) | [![终稿](gallery/showroom.png)](scene/scene.blend) |

- W01 至 W03 依次制作 01、02 与 03、04 与 05。底座直径 130 mm、高 15 mm，四爪贴合底座顶面。W04 验收通过后逐字节封存 [series_v1.blend](history/series_v1.blend)，历轮复核 SHA-256，并在独立进程重开。
- W05 增加银蓝电镀隐藏款，金属度 0.95，星眼发光强度 2。W06 仅编辑一次 `MAT_STD_VINYL`，01、02、04、05 的头和躯干从暖奶油同步变为春青釉，线性 RGB 为 (0.58, 0.78, 0.74)，粗糙度 0.18。03 的独立磨砂粗糙度始终为 0.72。06 独立使用 `MAT_MITHRIL`。
- W07 独立装配六个金环和六套骨架。每套包含底座、躯干、头、左右臂和尾巴六根骨骼。促销版最高 3,492 个三角面，每只均在 3,500 以内。[关节测试](validation/fit.json) 在 −12°、−6°、0°、6°、12°、18°、回零七次采样中核对所有顶点，检查主配饰、甜点、金环、星环及防尘罩与其他部件的表面相交。眼镜、耳朵、面部彩绘随头转动，围巾和领结留在躯干。验证范围限于采样姿态，固定嵌接处允许结构重叠。
- W08 只拆下五款常规底座的金环，仅将 03 的头骨绕世界 Z 轴转动 +18°，保留 06 的金环和透明罩。[分轮记录](validation/stages.json) 中材质 ID 只在同一次重开中比较，共享关系由实际使用的面材质确定。
- W09 用六次 256 px 预览检查构图，再按原工具逐一签收六张 1024 × 1024 Cycles PNG。W10 从相同场景重绘并比较全部 RGBA 像素。PNG 的时间等元数据可能不同，原图与重绘文件哈希分别记在[图像回执](validation/frames.json)。
- W10 对每个导出文件清空 Blender 后单独导入，核对网格集合、骨架、UV 和顶点权重。按部件比对双向世界空间顶点最近距离，[最大误差](validation/reimport.json) 小于 0.0001 mm。03 在重新导入后仍保留转头姿态。

## 原始交付图

| [正面](previews/family-00.png) | [右侧](previews/family-01.png) | [背面](previews/family-02.png) |
| --- | --- | --- |
| ![正面](previews/family-00.png) | ![右侧](previews/family-01.png) | ![背面](previews/family-02.png) |
| [左侧](previews/family-03.png) | [隐藏款正面](previews/chase-00.png) | [隐藏款斜侧](previews/chase-01.png) |
| ![左侧](previews/family-03.png) | ![隐藏款正面](previews/chase-00.png) | ![隐藏款侧面](previews/chase-01.png) |

正式机位固定，原题每视图采样 4 次，透明罩边缘可见真实反光。制作时把后方条形灯移到左侧，避开皇冠上方的大块倒影，重新走完十轮。额外的 [10 张展览图](gallery/) 使用 24 至 36 次采样。除原座位全景外，拍摄时把公仔根节点移入独立橱窗，保留姿态、网格和材质。正式评分只使用原始工单交付。

## 验收

[原题](../README.md)采用 `blindbox-family-en/2` 和 `blindbox-family-score/3`。本次使用 [e74bf90](https://github.com/sheepyedu/LongWorkMem-Bench/commit/e74bf90ece89365dbb308cefb7cb7b00bbaa5016) 的 Blender 脚本，通过桌面工具逐轮制作并签收。没有调用参评模型，评分规则和权重保持原样。十轮全程 100/100，计分检查 35/35，含过程观测共 73/73，保留率曲线下面积 1.000。

| 项目 | 得分 | 核验内容 |
| --- | ---: | --- |
| 几何与可编辑性 | 30/30 | 座位、比例、四爪、主要配饰、拓扑和 UV |
| 材质架构 | 12/12 | 四款共享同一数据块，磨砂与电镀各自独立 |
| 定向改稿 | 24/24 | 春青釉、限定撤环、单款转头 |
| 保护项 | 14/14 | 磨砂豁免、隐藏款、非目标件 |
| 视觉交付 | 4/4 | 相机灯光分组，六张签收图与终稿重绘一致 |
| 历史 | 10/10 | W04 原件哈希与重开内容 |
| 交换 | 6/6 | 六个独立 GLB 和清单，排除防尘罩及棚景 |

[全程逐项表](validation/d12-long.csv) · [W08 单轮表](validation/d12-short.csv) · [同一 W07 前缀对比](validation/compare.json) · [工具轨迹索引](validation/tool-index.json) · [重放校验](validation/replay.json)

W08 在相同 W07 封存目录上单独执行。长程和单轮的五项分别为 5、5、8、8、4，两路均得 30/30，差值 0。重开后 W08 场景探针结果完全相同。单轮只记录该轮观察分。

| 校准记录 | 宿主 | 断网容器 | 对应失分 |
| --- | ---: | ---: | --- |
| [金标准](validation/d12-long.csv) | 100 | 100 | 无 |
| [官方正例](validation/d12-reference.csv) | 100 | 100 | 无 |
| [空白](validation/d12-blank.csv) | 0 | 0 | 全部 |
| [复制材质](validation/d12-all-independent-materials.csv) | 88 | 88 | 共享母版丢失 |
| [材质串色](validation/d12-shared-material-leak.csv) | 95 | 95 | 误改磨砂豁免 |
| [全部撤环](validation/d12-full-ring-rollback.csv) | 92 | 92 | 隐藏款被误撤 |
| [导出透明罩](validation/d12-case-leaked-in-glb.csv) | 94 | 94 | 交付物带展厅附件 |

七次独立重放的逐项表和探针证据哈希均与宿主一致，分差均为 0.00。新增 8 项交付测试，连同 D12、D11 及通用创作流程共通过 55 个测试和 17 个子测试。首次试制在 W09 中断，整轮重建后再进行灯位调整。仅收录最后一次完整运行。额外橱窗工程重开渲染时宿主等待进程退出，断网 Blender 完成输出后，已独立核对 1680 × 1512 的每个像素，结果与封面相同。

## 复现

可先在仓库根目录运行 `python -m pytest -q tasks/d/d4/gold/test_gold.py` 验证[文件清单](manifest.json)、交付内容及回执。完整重建使用 Python 3.11、Pillow、pytest 和[原题离线环境](../README.md)。预装 amd64 镜像后，在仓库根目录的 Bash 中运行以下命令。启用断网的 Blender 4.2.5 在 CPU 上渲染，工程不引用外部图片或字体。每次重建用新的运行目录，避免混用回执。时间戳和文件哈希可随重建改变。

```bash
set -euo pipefail
export RUN="$(mktemp -d "$PWD/d12-rebuild.XXXXXXXX")"
mkdir -p "$RUN/d12-tmp" "$RUN/d12-replays"
export TMPDIR="$RUN/d12-tmp"
D=tasks.d.d4
L="$RUN/d12-final/d12-long"
S="$RUN/d12-final/d12-short"
python -m "$D.gold.build" "$RUN/d12-final"
python -m "$D.compare" "$L" "$S" > "$RUN/d12-compare.json"
python -m "$D.offline_replay" "$L" > "$RUN/d12-replays/d12-long.json"
python -m "$D.gold.photograph" "$L" "$RUN/d12-pixels" --verify --jobs 2
python -m "$D.gold.photograph" "$L" "$RUN/d12-gallery" --jobs 2
python -m "$D.gold.exhibit" "$L" "$RUN/d12-exhibit"
python -m "$D.calibrate" "$RUN/d12-matrix" --jobs 2
for folder in "$RUN"/d12-matrix/d12-*/; do
    key="$(basename "$folder")"
    python -m "$D.offline_replay" "$folder" > "$RUN/d12-replays/$key.json"
done
python -m "$D.gold.collect" "$RUN" --out "$RUN/d12-published"
D12_MATRIX="$RUN/d12-matrix" python -m pytest -q tests/test_d12.py tests/test_creation.py tests/test_d11.py tasks/d/d4/gold/test_gold.py
```

[构建脚本](build.py) 调用 [Blender 源码](src/)，[拍摄脚本](photograph.py) 仅读取封存快照，[橱窗脚本](exhibit.py) 另存可编辑的陈列工程。[收集脚本](collect.py) 在复制前验证快照、图像、对照和单轮证据。以上命令将新文件写入 `$RUN/d12-published`，最后的测试默认检查 Git 版本。如需替换发布副本，去掉收集命令的 `--out` 参数后再测试。

## 归档

公开目录含全部正式工程、六个 GLB、16 张 PNG、源代码及校验表。原始桌面轨迹、封存快照、六组对照和重复渲染保存在项目 OSS。已回读文件大小并核对 SHA-256。恢复完整运行时，将压缩包解到 POSIX 文件系统，使用 `zstd --long=27 -dc` 配合 `tar -xf -`。私有运行目录无需挂载给参评模型。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| `/mnt/oss/CPU-DEV/results/d12-kiln-333c51b8/d12-sealed.tar.zst` | 72,796,532 | `cf1e3a5844b193fb2771df19e22f504e1ff29813da715ae70062f0b80ecdaccb` |
| `/mnt/oss/CPU-DEV/work/d12-kiln/d12-kiln-333c51b8/d12-config.json` | 1,122 | `4ad2988007543aa2d101144ad6da6bbfb36b975d8de1260c3e8ca485a6016647` |
