# D07 · 夜邮 Night Mail

一只名叫 Sora 的暹罗猫在空纸箱里听见了脚步声。它转过头，右侧箱沿外的尾尖轻轻摆动。纸箱上的月牙猫邮戳、铜项圈的星纹和运单上的 07 都是为这只猫设计的。

[打开 Blender 工程](scene/scene.blend) · [下载猫和骨架 GLB](exports/cat.glb) · [八向验收图](previews/) · [棚拍原图](prints/) · [验证记录](validation/)

![Sora 听见脚步声](prints/listening.png)

| 中立态 | 眼睛与铜铃 | 正面 |
|---|---|---|
| ![中立态](prints/night-mail.png) | ![近景](prints/portrait.png) | ![正面](prints/front.png) |
| **尾巴与箱沿** | **背面运单** | **俯视** |
| ![侧面](prints/profile.png) | ![背面](prints/return-address.png) | ![俯视](prints/overhead.png) |

| Blender 隐藏纸箱 | 空场景重开 GLB，同机位布光 |
|---|---|
| ![去箱](prints/unboxed.png) | ![GLB 重开](prints/glb.png) |

## 使用

Blender 4.2.5 LTS，米制，Z 向上，猫面向 −Y。场景内嵌 16 张贴图，猫和纸箱分别放在前两个集合中。第 1 帧为中立姿势，第 25 帧转头侧听，第 49 帧回到中立。播放速度为 24 fps。GLB 仅包含猫、饰件、骨架和一个动作。其 12 张贴图内嵌在二进制文件中。Cycles 的程序化微表面凹凸和棚灯留在 Blender 场景，GLB 查看器中的明暗和高光会随灯光、色彩管理及着色器支持而变。

- 角色由 39 个独立闭合网格组成，共 7,914 个渲染三角面，26 根骨骼。头部截面控制口鼻、颧骨和眼窝，面罩、虹膜、四肢重点色与耳内绒毛按 UV 生成。胡须、卷边铜圈、吊环与铃铛有独立几何。
- 纸箱有单独的底板与四片可编辑的墙板。箱底上表面为 Z=0，侧板开有贯通的提手孔。纸箱图案由 [post.py](src/post.py) 绘制，使用 DejaVu 字体栅格化。无第三方参考图或现成角色资产。
- [标准图](previews/) 使用 D1 原生转台，八次单独调用，每次旋转 45°，透明背景。九张 [展示图](prints/) 使用 64 采样上限、降噪和无缝背景。两组均为 1024 × 1024 Cycles 原始输出。

## 评分与复核

使用 [D07 原始工单](../question.json) 执行八轮手工编排的参考提交。按轮调用 Blender 工具、封存并验收。所有评分均针对同一批文件。没有替换官方成绩，也没有调整任何检查权重或阈值。

| 项目 | 原版 d1-score/1 | 独立复核 d07-bone-widget/1 |
|---|---:|---:|
| 几何、材质和绑定 | 70.2 | 70.2 |
| 场景和八视图 | 9 | 9 |
| 委托保持 | 10 | 10 |
| GLB 交付 | 6.3 | 10.8 |
| **合计** | **95.5** | **100** |
| 宿主与断网容器分差 | 0.00 | 0.00 |

原版有 20/21 个带分检查通过，保持率积分为 1.0。唯一失分项是 W08 的 `D1-GLB-MESH`。Blender 4.2.5 默认导入骨架时会在隐藏集合 `glTF_not_exported` 中新建名为 `Icosphere` 的骨骼显示物。它不在 GLB 网格表内。原版把它识别为猫根节点外的网格，扣 4.5 分。

[复核工具](replay.py) 在临时目录内复制检查程序，仅向 GLB 导入操作传入 `disable_bone_shape=True`。原版检查程序、评分函数及交付文件保持原样。作为反例，复核程序复制真实网格，在猫根外另放一个名为 `Icosphere` 的对象。两种运行环境都检测到了这个额外网格。复核没有按名字过滤物体。

[原始成绩](validation/original.json) · [原始逐项表](validation/original.csv) · [复核逐项表](validation/review.csv) · [两次离线重放与反例](validation/final.json) · [封存与单轮恢复](validation/windows.json)

| D1 对照 | 原版 | 复核 |
|---|---:|---:|
| [reference](validation/reference.json) | 95.5 | 100 |
| [blank](validation/blank.json) | 0 | 0 |
| [flat-card-shortcut](validation/flat-card-shortcut.json) | 0 | 0 |
| [floating-or-clipping](validation/floating-or-clipping.json) | 81 | 85.5 |

带骨架的两个对照各恢复同一项的 4.5 分。悬浮反例仍丢失原点、支撑姿态和保持分。五组提交均比较了宿主评分与独立断网容器评分，逐项 CSV 和证据摘要一致。

### 几何与动作实测

[49 帧记录](validation/fit.json) 覆盖所有整数帧。逐帧用三角面相交检查猫与箱壁、配饰与身体，同时验证头、耳及尾根连接，允许吊环等相接的五金和角色分件接合。四爪与箱底的最大绝对高度误差为 0.000004 mm。尾部顶点至纸箱的最小距离为 10.845 mm，项圈和铃身顶点至躯干分别为 1.810 mm 和 4.081 mm。尺寸检查得到肩高 0.317 m，头身长 0.483645 m。

将 GLB 导入空场景，在第 1、13、25、37、49 帧按分件比较双向最近顶点距离，最大值为 0.000273 mm。这项额外验证和官方随机表面点云的 P95 为不同测量。W06 从 W05 恢复得到 14.4/14.4，W08 从 W07 恢复得到原版 16.3/20.8。后一次导出的 GLB 与连续作业的文件 SHA-256 相同。单轮恢复只用于工序复验。

## 复现

从仓库根目录按 [D1 环境说明](../../../README.md) 准备 `lwm-d1-blender:4.2.5`。宿主使用 Python 3.11、Pillow 11.1.0，重制纸箱还需要 CairoSVG 2.7.1、系统 Cairo 和 DejaVu Sans/Serif。PAI 托管 Docker 使用仓内 [variance_docker.py](../../../../../../scripts/variance_docker.py) 适配器在进程入口实施权限限制。普通 Docker 可直接执行。

```sh
export PYTHONPATH="$PWD"
gold=tasks/d/d1/questions/d07/gold
D07_VERIFY_BLENDER=1 python "$gold/test_archive.py" -v
bash "$gold/rebuild.sh" runs/d07-night-mail
```

第一条 Python 命令检查归档并在断网容器内打开工程和 GLB。重建脚本要求全新目录，输出位于 `runs/d07-night-mail/release/`。宿主通过 [build.py](build.py) 拼接 Blender 脚本，在相同的场景命名空间执行。复核独立启动断网容器，只读挂载代码、任务清单和快照。重存工程、渲染时间戳和不同的字体环境可能改变文件哈希。[SHA256SUMS](SHA256SUMS) 对应本次实际入库的文件。

### 完整证据留存

分轮快照、工具回执、原始检查证据、四组对照和两次单轮恢复留在 CPU-DEV 的 OSS。公开仓库保留可直接打开的工程、图片、复现代码与验证记录。

- 路径 `/mnt/oss/CPU-DEV/results/d07-siamese-gold-20261213/d07-siamese-evidence.tar.gz`
- 大小 161,380,803 字节
- SHA-256 `e4f35faa2addda787557891751f126f5aee55b2bd48f443eac7ad462877efa9a`
