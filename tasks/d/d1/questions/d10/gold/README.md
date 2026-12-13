# Seven Paws · 猫咖巡展

[终稿工程](scene/scene.blend) · [四猫开业版](history/showroom_v1.blend) · [独立模型目录](exports/catalog.json) · [官方明细](validation/checks.csv) · [离线复核](validation/replay.json)

![七只猫的冬日下午](gallery/hero.png)

一座可从四周观看的咖啡岛，三排展位从前台延伸到两辆点心车之间。正中央的 Earl Grey 在巡展时换上银项圈，朝自己的左边转头。沿着两只前爪往上看，可以看到银铃的小吊环。相邻的 Buttermilk 仍戴原来的铜项圈。

| W04 · 开业 | W10 · 巡展 |
| --- | --- |
| [![四猫签收](gallery/opening.png)](gallery/opening.png) | [![七猫终稿](gallery/hero.png)](gallery/hero.png) |
| W07 · 六猫签名封存后，同机位取两只 | W08 · 仅右侧折耳猫收到 A 版改稿 |
| [![改稿前](gallery/before.png)](gallery/before.png) | [![改稿后](gallery/after.png)](gallery/after.png) |

## 七件独立展品

全部从零构造。轮廓以毫米绘制，建模后转换为米。每只猫有独立材质、分件 UV、19 根骨骼及带权重的躯干、四肢、尾巴、头、耳及眼睛。深色面罩、白袜、尾环和虹膜按表面分区着色，触须、鼻口、颊毛和颈饰有独立立体轮廓。灯罩、金属包边、木拼花、搪瓷牌、坐垫、咖啡机、泡芙架和绿植都在展厅工程中。

| 展签 | 单品照 | 独立下载 | A 版三角面 | 辨识细节 |
| --- | --- | --- | ---: | --- |
| 01 Buttermilk | [布偶](gallery/cat-01.png) | [CAT-01.glb](exports/CAT-01.glb) | 7,030 | 蓝眼、倒 V 面罩、深色爪尖和尾尖 |
| 02 Earl Grey | [苏格兰折耳](gallery/cat-02.png) | [CAT-02.glb](exports/CAT-02.glb) | 7,670 | 双层前折耳、琥珀眼、白袜、银铃 |
| 03 Fig | [斯芬克斯](gallery/cat-03.png) | [CAT-03.glb](exports/CAT-03.glb) | 6,626 | 高耳、额纹、纤细尾巴和暖粉色次表面 |
| 04 Marmalade | [橘虎斑](gallery/cat-04.png) | [CAT-04.glb](exports/CAT-04.glb) | 7,058 | 宽躯干、橙色环纹尾、黏土哑光 |
| 05 Sesame | [三花](gallery/cat-05.png) | [CAT-05.glb](exports/CAT-05.glb) | 2,302 | 低多边形平面着色、左右不对称的炭黑与橘色斑块 |
| 06 Walnut | [缅因](gallery/cat-06.png) | [CAT-06.glb](exports/CAT-06.glb) | 7,354 | 三簇耳尖毛、宽口鼻、蓬松尾 |
| 07 Oolong | [赛博燕尾服猫](gallery/cat-07.png) | [CAT-07.glb](exports/CAT-07.glb) | 7,542 | 深蓝金属外壳、耳机电平灯、眼睛与背尾分段发光 |

| 银铃细节 | 另一份授权 B · 缅因猫 | 赛博燕尾服猫 |
| --- | --- | --- |
| ![A 版](gallery/detail.png) | ![B 版](gallery/maine.png) | ![发光](gallery/cat-07.png) |

## 全部 29 张原生渲染图

[逐图来源、机位批次、采样上限与 SHA-256](validation/photos.json)。每张 1024 × 1024。保留 Cycles 原始 PNG。公开工程和七个 GLB 对应 A 版，只有 `maine.png` 特写取自 B 版。

- [巡展主图](gallery/hero.png) · [中轴正面](gallery/front.png) · [45° 斜侧](gallery/arcade.png) · [背面招牌与吧台](gallery/reverse.png) · [俯视工位](gallery/plan.png) · [蓝调时刻](gallery/dusk.png) · [咖啡机细节](gallery/service.png)
- [开业四猫](gallery/opening.png) · [改稿前](gallery/before.png) · [改稿后](gallery/after.png) · [A 授权特写](gallery/detail.png) · [B 授权特写](gallery/maine.png)
- 七张单品照见上表。清空 Blender 后仅导入七个 GLB 的[正面](gallery/glb-lineup.png)与[背面](gallery/glb-back.png)可核对每只猫的完整轮廓。
- 宿主标准转台固定为 16 采样、透明底，每 45° 一张。[00](previews/view-00.png) · [01](previews/view-01.png) · [02](previews/view-02.png) · [03](previews/view-03.png) · [04](previews/view-04.png) · [05](previews/view-05.png) · [06](previews/view-06.png) · [07](previews/view-07.png)
- 展示图使用 CPU Cycles、72 采样上限和降噪。标准转台保持官方低视线，前后排和招牌会发生透视遮挡。正面高机位和俯视图用于读展签，GLB 背视图补齐招牌后面的花纹。单品、改稿和咖啡机近景在独立渲染进程中隐藏无关展品，增加棚拍地面和灯光。未改写封存场景。

![黄昏](gallery/dusk.png)

## 从十轮到交付

| 工单 | 实际落盘与核验 |
| --- | --- |
| W01–W04 | 从空场景开始，按合同的座位加入 01–04。W04 的场景、历史副本、宿主回执和 W10 提交的历史文件四份 SHA-256 相同。独立重开核对四猫、摄影机和展厅签名。 |
| W05–W07 | 加入 05、06，完成六套骨架，检查六组头尾变形。保留 W07 完整场景和逐猫签名。 |
| W08 | A 修改 02，B 修改 06。更换项圈材质、添加单独挂铃、仅驱动头骨转向约 +20°。其余五只的 W07、W08、W09、W10 签名逐一相同。 |
| W09–W10 | 加入并绑定 07。按角色根逐一导出，封存场景、历史和七条目录记录。检查 GLB 回读后的材质、UV、顶点、骨架、发光、额外网格及支架。 |

A、B 均用原生十轮工作台、相同构建器和独立工作目录。所有 Blender 操作运行在禁网、只读根文件系统中，加载工程时关闭自动执行。每份重放分别启动宿主评分器及只挂载代码、快照、签收回执与 manifest 的独立容器评分器。后者只见回环接口，直接调用镜像内 Blender。两端逐项 CSV 和 19 份 Blender 探针记录的规范化哈希分别完全一致。

| 版本 | 建模 | 定向修改 | 五猫保护 | 历史 | 交换 | 宿主 | 断网 | 差值 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [A · CAT-02](validation/grade.json) | 35 | 25 | 15 | 15 | 10 | 100 | 100 | 0.00 |
| [B · CAT-06](validation/B/grade.json) | 35 | 25 | 15 | 15 | 10 | 100 | 100 | 0.00 |

两版各 45 个计分项、100 个过程项通过。W07 仅含零分检查，框架的 `clean_windows` 只计算存在非零分项的窗口，因此记录为 9。两版的 `retention_auc` 均为 1.0。所有图片只供视觉核查。

- [A 证据](validation/evidence.json) · [A 分轮](validation/per_window_metrics.csv) · [A 物理测量](validation/geometry.json) · [A 重放](validation/replay.json)
- [B 证据](validation/B/evidence.json) · [B 分轮](validation/B/per_window_metrics.csv) · [B 物理测量](validation/B/geometry.json) · [B 重放](validation/B/replay.json) · [B 逐项](validation/B/checks.csv)

### 评分器和对照校准

旧版 Blender 回读会自动生成名为 `Icosphere` 的骨骼显示网格，导致干净的带骨骼导出丢失交换分。同一组最终快照分别调用基线 `be8c27942825d186bd5739244b805fdf87543f5a` 的评分函数和本版评分器，A、B 均从 90 变为 100。变化只涉及七条 `D2-GLB-CATALOG`。D2 回读显式关闭显示网格生成。额外夹带一个名为 `Icosphere` 的真实立方体仍会被识别。D1 保留原默认行为。另修正了旧对照恒选 02、使 A 的错猫反例改中授权猫的问题。工单、评分权重和阈值均未改动。

[旧 A 明细](validation/original-checks.csv) · [旧 B 明细](validation/B/original-checks.csv) · [真实 GLB 夹带试验](validation/importer.json) · [24 次对照的分维度结果和校验值](validation/controls.json)

| 对照 | 旧 A | 旧 B | 新 A | 新 B | 修订版失分位置 |
| --- | ---: | ---: | ---: | ---: | --- |
| reference | 90 | 90 | 100 | 100 | 无 |
| blank | 0 | 0 | 0 | 0 | 无有效交付 |
| shared-material-leak | 75 | 75 | 85 | 85 | 5 只保护猫共 15 |
| wrong-cat-flipped | 90 | 62 | 72 | 72 | 主推修改 25、误改保护猫 3 |
| floating-or-clipping | 76 | 76 | 86 | 86 | 7 组位置与接地共 14 |
| flat-card-shortcut | 0 | 0 | 0 | 0 | 无有效立体展品 |

### 工艺复核与范围

补充检查在官方评分后运行。首轮目检和连接检查发现银铃吊环与项圈相距约 0.8 mm。调整接点后，两版都从 W01 重新构建，重新导出并重放。两版终态各检查 377 个角色壳体与 932 个展台网格壳体。连接检查按共边拓扑分组，使用三角面相交或小于 0.003 mm 的表面距离确认接合。脚底取世界坐标最低点，28 只脚掌均落在 z = 0。额外检查包括各角色壳体的流形、朝向和非邻接面自交，猫之间、猫与道具、尾与爪头、项圈及铃与身体的碰撞。耳根、四肢与躯干、装配件及镶嵌细节有意接合。该检查面向实际交付姿态，没有遍历任意骨骼极限动作。独立逐件导入后按同名网格做双向最近顶点检查，实测最大误差小于 0.001 mm。眼部包围盒连线只用于比对导出前后朝向，实际转角以骨骼记录为准。

## 离线复现

需要 Python 3.11、Pillow、Docker 和 [D1 离线镜像](../../../README.md)。此次使用 Blender 4.2.5 LTS、linux/amd64、CPU、镜像 ID `sha256:cfed5b2885f94551aedcae16588f531f72341e3c2184ae186c5e972a6303b1e7`。镜像已在本机准备好，运行时禁止拉取，容器使用 `--network none`。

在仓库根执行。脚本要求全新目录，存放快照的文件系统需能被 Docker 绑定挂载。若使用托管 Docker，请先按所在环境配置仓库的运行包装器。

```sh
G=tasks/d/d1/questions/d10/gold
(cd "$G" && sha256sum -c validation/SHA256SUMS)
python -m pytest -q tests/test_creation.py tests/test_d08_gold.py tests/test_d10_gold.py
D10_JOBS=4 bash "$G/rebuild.sh" "$PWD/d10-local/d10-reproduction"
```

- [build.py](build.py) 驱动官方工作台。[author.py](src/author.py) 消费单轮指令并按阶段持久化。[forms.py](src/forms.py)、[cats.py](src/cats.py) 和 [cafe.py](src/cafe.py) 提供网格、材质、绑定和陈列实现。
- [replay.py](replay.py) 复核宿主与独立禁网容器的分数及证据。[photograph.py](photograph.py) 将机位映射到快照，调用原生转台和 [render.py](src/render.py)。已有快照的补拍可指定 `--only hero detail`。
- [verify.py](verify.py) 收集计分、封存、目录、照片和校验清单。[inspect_gold.py](src/inspect_gold.py) 与 [joins.py](src/joins.py) 实施额外几何测量。[regression.py](regression.py) 构造同名网格反例，在临时副本中导入。
- [本次文件清单](validation/manifest.json) 列出文件大小和 SHA-256，排除清单本身和 [SHA256SUMS](validation/SHA256SUMS)。后者还校验清单。重新保存的 Blender 文件、PNG 时间信息可能产生新的文件哈希。验证同一次封存的哈希、分项证据和重放分差。
- 重建目录中的 `release/` 只生成当前版本的二进制、图片和验证结果。旧评分明细来自历史代码单独运行，保留在此次提交及归档中。旧版工单对照必须由对应评分版本读取。历史复核调用基线的 `evaluate` 对最终快照副本直接验分，未把旧分数混入新 manifest。
- 本次运行位置为 `/root/orca/workspaces/CPU-DEV/d10-cafe-gold/d10-local`。解开下方终稿压缩包即可恢复两个完整运行目录。逐轮文件位于 `d10-A/snapshots/1` 至 `d10-A/snapshots/10`，B 版同结构。W07 六猫场景在 `d10-A/snapshots/7/scene/scene.blend`。主交付保留 A 版，B 版工程和七个 GLB 均在终稿压缩包的 `d10-B/snapshots/10/` 内。

## 仅存内部 OSS 的过程归档

三份数据都已回读核验。终稿使用 `d10-signed-runs.tar.zst`。无须取回首轮诊断包即可复核交付。未把容器镜像、过程快照和原始运行日志纳入 Git。

| 归档绝对路径 | 用途 | 字节 | SHA-256 |
| --- | --- | ---: | --- |
| `/mnt/oss/CPU-DEV/results/d10-cafe-gold/d10-signed-runs.tar.zst` | 吊环修正后最终 A/B 全量封存、原分复核与双端重放 | 93,147,069 | `5cee01ab9a605e257c8b66f66da4bf677172abec7fb0b303e4a1d0930e3c43c5` |
| `/mnt/oss/CPU-DEV/results/d10-cafe-gold/d10-control-runs.tar.zst` | 两版评分器 × 两份授权 × 六组对照 | 26,909,157 | `424888d532ec3910442291d51d0a40386202fc2d2b4e92d23121a0d0a398593f` |
| `/mnt/oss/CPU-DEV/results/d10-cafe-gold/d10-gold-runs.tar.zst` | 首轮工艺诊断，保留吊环接点修正前的快照 | 93,008,445 | `9bc56967c22d150e6d5337bd7f2edc720d4179c9234d4fb2fdf917fcd79174fa` |
