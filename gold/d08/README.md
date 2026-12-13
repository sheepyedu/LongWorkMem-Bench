# 墨点的星夜邮局 · D08

![墨点坐在邮局的木柜台上，身旁有一只红邮筒，窗外是月亮和灯火。](gallery/midnight.png)

最后一封信已经封好。窗外传来声音，墨点动了动耳尖，歪过头，铜铃跟着白尾梢摇了一下。

[下载带动作的猫](exports/cat.glb) · [打开 Blender 工程](scene/scene.blend) · [离线交互预览](pip.html) · [W04 历史版](history/pip_v1.blend) · [原题](../../tasks/d/d1/questions/d08/README.md) · [验收结果](validation/grade.json)

| 正面近景 | 侧耳听信 | 背面细节 |
| --- | --- | --- |
| [![眼睛、粉鼻和两层铜铃](gallery/portrait.png)](gallery/portrait.png) | [![第 40 帧的歪头和白尾梢](gallery/listen.png)](gallery/listen.png) | [![后脑的白星、项圈扣和尾根](gallery/seal.png)](gallery/seal.png) |

## 看模型

- 下载 [pip.html](pip.html) 原文件，在支持 WebGL 2 和 gzip 解压的现代浏览器中打开。拖动旋转、滚轮或双指缩放，空格播放。可以切换四个机位、线框和时间轴。页面内嵌正式 GLB，打开后无需联网。预览用顶点环境遮蔽和简化光照，出版图使用 Cycles。
- [scene.blend](scene/scene.blend) 保留可编辑的猫、邮局和摄影棚。Blender 4.2.5 打开后默认使用 `Midnight`。集合 01 是角色，02–04 是柜台、信件和城市，05 和 06 是摄影机与灯光。隐藏 02–04 可单独查看角色。场景以米为单位，正面朝 −Y。
- [cat.glb](exports/cat.glb) 包含角色、骨架和一段 24 fps 的 4 秒循环。第 1 和 97 帧端坐，第 14 帧眨眼，第 29 帧转耳，第 40 帧歪头。导出时排除场景道具、相机和灯光。
- 四幅展示图来自封存的 W08 工程。主图 1600 × 1200，另三幅各 1200 × 1200。猫、邮筒、信封、木纹、窗外楼群和星月均由工程生成，无外部贴图。

## 八张标准转台图

从正面开始，每次旋转 45°。点击可查看 1024 × 1024 的透明背景原图。

| 0° | 45° | 90° | 135° |
| --- | --- | --- | --- |
| [![0°](previews/view-00.png)](previews/view-00.png) | [![45°](previews/view-01.png)](previews/view-01.png) | [![90°](previews/view-02.png)](previews/view-02.png) | [![135°](previews/view-03.png)](previews/view-03.png) |
| **180°** | **225°** | **270°** | **315°** |
| [![180°](previews/view-04.png)](previews/view-04.png) | [![225°](previews/view-05.png)](previews/view-05.png) | [![270°](previews/view-06.png)](previews/view-06.png) | [![315°](previews/view-07.png)](previews/view-07.png) |

## 从白模到交付

[八轮构建](build.py) 通过 D1 工单系统依次保存工程和封存快照。原题的材料版本为 `cat-pipeline-en/1`，评分版本为 `d1-score/1`。采用原题白模、绑定、保留和交付要求。除说明文档里的链接外，题目和原始评分代码保持原样。

| 轮次 | 工艺与验证 | 得分 |
| --- | --- | ---: |
| W01 | 用正交体块建白模。保留独立头身、前后爪、耳、长尾和五官 | 10.8 |
| W02 | 根节点归零，四爪贴地，肩高 315 mm，头身长度 437 mm | 9.0 |
| W03 | 只提取体素边界，合并同材质共面区域，焊接交接边并校正法线 | 10.8 |
| W04 | 白胸、四只白袜、尾尖、脸颊与后脑星斑定形。项圈内腔给颈部留空，扣环独立连接铜铃。保存历史版 | 14.4 |
| W05 | 在单位 UV 区内排列相连的平面岛。31 种材质区分哑光深色外壳、眼睛、高光和金属配件 | 10.8 |
| W06 | 25 根骨骼，分段尾链、两侧耳朵、眼和铃铛单独驱动。试动作后保存中立姿态 | 14.4 |
| W07 | 分离相机与灯光，布置微缩邮局，逐角度调用原题 Cycles 转台工具 | 9.0 |
| W08 | 导出猫和骨架，空场景重开，复核原委托、四爪接地和文件内容。工程与 W07 逐字节相同 | 20.8 |

**总分 100 / 100**。几何与可编辑性 70.2，视觉交付 9.0，原委托保留 10.0，交换格式 10.8。21 项计分检查和 18 条过程记录全部通过，`retention_auc = 1.0`。[逐项明细](validation/checks.csv) · [分轮结果](validation/per_window_metrics.csv) · [原始证据](review/blender/) · [八轮签名](validation/asset.json)

四张邮局照片、动作循环、浏览器交互和下述补充复核均不占额外分值。

## 独立复核

- **几何**。18 个可编辑网格，3,573 个源顶点，7,070 个三角面，预算 8,000。所有部件封闭，法线一致。初稿虽然得到 100 分，但左右侧视图各有一块前腿发黑。[共面检查](planes.py) 定位到前腿、鼻尖和铃扣总计 7 处部件间面片重叠。调整尺寸后重走 W01–W08，得分仍为 100。中立帧 7,070 个三角面分布在 628 个轴对齐平面上，复查无跨部件共面面积重叠。
- **动作**。在源场景和重新导入的 GLB 中分别检查 97 帧，每帧检查 153 对网格的表面接触。16 组装配关系始终存在，未检出额外交叉、单网格自交或项圈和铃铛侵入身体。环绕颈部的项圈有间隙。躯干法线与最近世界轴点积的绝对值最小为 0.99999994，四爪离地误差最大 0.000038 mm 以内。[接触明细](validation/joints.json) · [动作抽查](validation/sweep.json)
- **UV 与交换**。UV 无翻面、无重叠，占用率约 47.46%。重开后按部件映射分裂顶点，三角绕序、材质分配、UV 均核对通过。97 帧逐点最大位置差 0.0004057 mm，最大 UV 差小于 0.00000003。原题另以两组表面采样估算第 95 百分位距离，结果为 27.09 mm。这一数值包含采样差异。[直接测量](validation/motion.json) · [原题采样](review/blender/08-roundtrip-cat__root.json)
- **转台与历史**。W04–W08 的 [pip_v1.blend](history/pip_v1.blend) 与 W04 封存场景哈希一致，重开后全量检查结果相同。独立进程从 W07 重新渲染八视图，与交付 PNG 解码后的 RGBA 比较，每张差异像素为 0。[历史重开](validation/archive.json) · [像素记录](validation/views.json)
- **重放**。宿主和只读断网容器各自重新评分，结果 100.00 / 100.00，分差 0.00。逐项 CSV 和 10 份 Blender 证据的合并哈希一致。容器只见回环网卡 `lo`。基线 `9dd0c7b` 构建，另将同一批封存文件交给 `d6a32cb` 版本复核，结果一致。[重放结果](validation/parity.json) · [主线复核](validation/upstream.json)
- **末轮复跑**。D08 的对照窗口是 W08。从同一份 W07 快照出发，补发 W01 原合同，单独执行 W08。连续和独立流程均为 20.8 / 20.8，差值 0，GLB 字节相同。这里检验确定性构建流程的复现性，不用于推断模型记忆能力。[配对记录](validation/paired.json)

### GLB 兼容性

[Khronos 校验](validation/gltf-validator.json) 有 0 个错误、18 条 `NODE_SKINNED_MESH_NON_ROOT` 警告和 96 条未使用 UV 的提示。18 个蒙皮节点保留原题要求的角色层级。调整姿态应操作骨架，避免依赖网格父节点的单独变换。纯色 PBR 仍保留 UV 供后续贴图。Blender 默认导入会建立 `Icosphere` 骨骼显示辅助物，关闭骨骼形状后只剩 18 个角色网格。

[浏览器测试](validation/browser.json) 用桌面和 375 px 移动布局打开本地文件，检查播放、拖动、缩放、线框、键盘、预设机位和下载。六个抽样帧中，首尾帧画面相同，其余四帧各不相同。下载的 GLB 与交付文件哈希相等。

### 对照标定

| 原题对照 | 总分 | 结果 |
| --- | ---: | --- |
| `reference` | 94.6 | 原有参考件的项圈、铃铛与身体相交，W04 配饰项扣 5.4。保留该基线供复核 |
| `blank` | 0 | 缺少作品 |
| `floating-or-clipping` | 82.5 | 接地、轴向、姿态、配饰和终态检查未通过 |
| `flat-card-shortcut` | 0 | 缺少可编辑的立体结构 |

[四组完整结果](validation/controls.json) 含失败检查 ID 和分项。另在独立副本做[三项反例](validation/challenges.json)。只旋转角色根节点时，躯干局部法线仍然对齐，世界轴检查失败。去掉躯干白色时，黑白材质检查失败。将铜铃沿 +Y 移动 50 mm 后，穿模检查失败。三项各自只触发对应探针，正式快照保持只读。

## 复现

在仓库根目录运行。使用 Python 3.11、Pillow、Shapely、pytest、仓库依赖和可挂载工作目录的 Linux AMD64 Docker。先按 [D1 镜像说明](../../tasks/d/d1/README.md) 准备 `lwm-d1-blender:4.2.5`。构建固定本地镜像 ID，每个 Blender 进程在离线容器内运行。本次实测在 PAI 使用仓内 [Docker 权限适配器](../../scripts/variance_docker.py)。

```sh
set -eu
mkdir -p d08-local
work="$(mktemp -d "$PWD/d08-local/d08-build.XXXXXXXX")"
python -m gold.d08.build "$work/d08-gold" --jobs 4
python -m gold.d08.build "$work/d08-repeat" --prefix-run "$work/d08-gold"
for c in reference blank floating-or-clipping flat-card-shortcut
do
  python -m tasks.d.d1.questions control d08 "$work/d08-base-$c" --control "$c" --images
done
python -m gold.d08.verify "$work/d08-gold" "$work/d08-release" \
  --isolated "$work/d08-repeat" --control-prefix "$work/d08-base-"
python -m gold.d08.build "$work/d08-gold" --gallery "$work/d08-release/gallery" --jobs 4
python -m gold.d08.viewer "$work/d08-gold" "$work/d08-release/pip.html"
python -m gold.d08.verify "$work/d08-gold" "$work/d08-release" --inventory
python -m pytest -q tests/test_creation.py tests/test_d08_gold.py
```

[verify.py](verify.py) 对新封存执行测量、对照、重放和逐像素核验。最后一条命令检查仓库内的发布文件。不同运行的保存时间、容器环境、CPU 或 PNG 元数据会影响字节哈希。请在同一次封存上比较重放结果。[manifest.json](manifest.json) 登记当前目录下除清单本身外的交付文件、大小、SHA-256 和构建版本。

浏览器与 Khronos 检查是独立的发布验证，可选用 Node.js 22 在单独的测试目录复跑。提前为该目录准备 `puppeteer-core@24.43.1`、`@sparticuz/chromium@141.0.0` 和 `gltf-validator@2.0.0-dev.3.10`。若使用本地浏览器，可设置 `CHROME_BIN` 指向 Chromium 可执行文件并省略打包版 Chromium。渲染与评分容器不依赖这些包。

```sh
gold="$PWD/gold/d08"
export gold
cd "$work/d08-browser-deps"
node "$gold/web/smoke.mjs" "$work/d08-browser"
node - <<'JS'
const fs = require('node:fs')
const data = fs.readFileSync(process.env.gold + '/exports/cat.glb')
require('gltf-validator').validateBytes(data, {uri: 'cat.glb'}).then(report => {
  delete report.validatedAt
  fs.writeFileSync('d08-validator.json', JSON.stringify(report, null, 2))
  if (report.issues.numErrors) process.exitCode = 1
})
JS
```

## 过程归档

原始轮次快照与对照单独留存，已从项目 OSS 回读并验证大小和 SHA-256。仓库包含作品、源码、报告和重建方法，独立复现无需读取私有归档。

| 内容 | 绝对路径 | 字节 | SHA-256 |
| --- | --- | ---: | --- |
| 八轮封存与独立 W08 | `/mnt/oss/CPU-DEV/results/d08-tuxedo-20261213-0517/d08-seals.tar.zst` | 36702555 | `8bb8014e3a34dece4802d555f6e12ee3781e929fe61e32ad45b5195f928cfa47` |
| 原题四组对照 | `/mnt/oss/CPU-DEV/work/d08-tuxedo-gold/d08-tuxedo-20261213-0517/d08-controls.tar.zst` | 20693435 | `10f8e6f32a4d144bf979366a15fca052b83268dc37912b95f22e6e29a016e386` |
