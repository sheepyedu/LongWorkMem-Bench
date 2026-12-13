# D13 · 狐耳和风少女终检

[题目与工单](../../../tasks/d/d1/questions/d13/) · [金标准工程与 14 张渲染图](../../../tasks/d/d5/gold/) · [逐项成绩](../../../rollout/d13/checks.csv) · [脱敏轨迹](../../../rollout/d13/) · [原始盲测报告](frozen.md)

两次原生运行均在 `66db9fd` 的 `fox-sheet-en/1` 上完成。先在 `d9cf68a` 修复客户端图片回执校验，再以 `fox-sheet-score/2` 重新评估相同的八轮快照。未重新调用模型，没有把新工单注入旧轨迹。新开局使用 `fox-sheet-en/2`。两个版本均保留相同的 16 个计分项、分值、轮次与数值门槛，留存与归档的判定语义有变化。每个模型只有一次完整提交，此处的分差不支持泛化排名。

| 模型 | 冻结总分 | 冻结观测 | 图片回执复核 | 最终复核 | 留存 AUC |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-6.1 Terra | 72 | 72 | 72 | 86 | 0.833333 |
| DeepSeek 4.1 Flash | 无效 | 71 | 71 | 90 | 1.0 |
| 祭夜彩重 | 100 | 100 | 100 | 100 | 1.0 |

| 维度 | 满分 | GPT | DeepSeek | 金标准 |
| --- | ---: | ---: | ---: | ---: |
| 还原 | 32 | 25 | 25 | 32 |
| 几何与编辑 | 22 | 22 | 22 | 22 |
| 绑定与表情 | 18 | 11 | 18 | 18 |
| 祭典改稿 | 6 | 6 | 6 | 6 |
| 留存 | 8 | 8 | 8 | 8 |
| 历史重开 | 6 | 6 | 6 | 6 |
| 渲染 | 3 | 3 | 0 | 3 |
| 交换 | 5 | 5 | 5 | 5 |

## 差异归因

- GPT 的 W04 双臂旋转各有 21 条边拉伸超过 40 毫米，峰值约 60.6 毫米，仍扣绑定 7 分。W05 之后各剩一条，约 41.9 毫米。最终留存改为逐肢比较超限边数与峰值，任一恶化仍失败。静置矩阵、层级、权重、动作及表情仍需有效。留存恢复 8 分，原版重开恢复 6 分。精细轮廓仍扣 7 分。
- DeepSeek 在 inner 合并了膝饰。旧实现把饰带的 0.542 米最低点当作内搭下摆。新探针按连通片选取胸腰区域，保留原完整衣片尺寸检查。恢复分层 5 分、留存 8 分、归档 6 分。精细轮廓仍扣 7 分。第 257 次工具调用重画了六张验收图，哈希均不符，仍扣 3 分。新版明确不可覆盖，并返回逐图哈希。
- 归档要求 W04 签收文件、W04 场景与所有后续历史副本匹配，独立重开还需比较网格、骨架、形态键与动作。两路的原始档案都满足要求。改稿检测额外材质串改和仅改名却沿用原材质的饰边。交换检查增加源端预算与材质校验。拒绝重复骨名映射、重复 JSON 名称和冲突别名，合法数组次序变化可接受。
- 原生回执逐条复核，保留 3,627 行脱敏事件、请求、响应、提示、回复和工具记录摘要。未发现评分标记、未来工单或凭据命中。GPT 上游 HTTP 内容不可见。原始记录不进入 Git，完整扫描范围、两次中断和用量口径见冻结报告。

## 校准与金标准

[六组对照](../../../rollout/d13/controls.json) 的逐项状态及得分与原校准相同。reference、blank、silhouette-card-cheat、generic-human-cylinder、retopo-breaks-rig-and-keys、missing-glb-shapekeys 依次为 100、0、0、0、87、95。每组容器与宿主均同分。W06 前缀消融 6/6，只计本轮。

金标准从第一阶段原提交复评和全新八轮重建均获 100 分。独立重建的宿主和断网 Docker 重放分差为 0.00，前缀复测的场景测量与完整 W06 一致。GLB 与第一阶段逐字节一致，六张验收图和八张补充图的 RGB 像素均一致。归档、截图字节哈希按各自运行核验。原版金标准保留于本地提交 `2905c16` 和单独的 OSS 归档。新包 manifest 中 revision 指运行时的 Git 基线，最终评分器见本报告所在提交。

仓库测试集 99 项和 20 个子测试通过。16 个 D12 外部对照测试和两项 macOS Office 测试因环境条件跳过。角色比例及轮廓来自未标定的手绘图。金标准七对重点表面在两种姿态均零相交，此结论不涵盖任意动作或衣物的全部叠层。

## 许可与复现范围

[官方角色介绍](https://tsukimitsuki.net/about/)及[粉丝创作指南](https://charaforio.com/ja/ip/tsukimi_tsuki?content=latest&guideline=show)没有提供通用开源许可。委托方确认本项目评测、衍生模型、源码和截图公开分发已获授权，书面依据待补。本分支当前文件树移除了此前基线中的原图，不重写既有公开历史。复现者须自行准备具备相应使用权的本地副本，设置 D13_REFERENCE，校验值见[离线说明](../../../tasks/d/d5/)。

## 保留在 OSS 和本机的文件

下表为交付归档与宿主 Blender。每组归档的本地副本与 OSS 内容相同。两份原始模型包中含完整运行材料，仅供获授权的维护者使用。未新增镜像 tar 或 rootfs 包。镜像由固定 Dockerfile 和本地缓存提供，镜像 ID 见金标准 manifest。

| 绝对路径 | 字节 | SHA-256 |
| --- | ---: | --- |
| `/mnt/oss/CPU-DEV/results/d13-fox-bf227b73/d13-controls.tar.gz` | 243515558 | `2a5fb6a9b5120bbfb08e9315e2c1108dcb45786ad81c78c87a92291738b2ef16` |
| `/mnt/oss/CPU-DEV/results/d13-fox-bf227b73/d13-fox-account.tar.zst` | 26384349 | `e3eefb2a94a1d47484c66fb76acb1dd808780c58ac8a82d81eb0d5f7ac13f5fe` |
| `/mnt/oss/CPU-DEV/results/d13-fox-bf227b73/d13-fox-deepseek.tar.zst` | 533062877 | `4e2f45d6b86d1a7cd69c1a8e049c9ec5fe9e46463f362e82af2d6d802d3c73c0` |
| `/mnt/oss/CPU-DEV/results/d13-fox-bf227b73/d13-fox-report.html` | 20964470 | `2c08d9176075af317a052a57a16e83f4bea26648bcc741d13a7df5e8978a2929` |
| `/mnt/oss/CPU-DEV/results/d13-fox-bf227b73/d13-fox-review.bundle` | 51060 | `76045bc63352a7e01a1a2c14a515ffb3d5910eb7dbad9eeda8f660588718b552` |
| `/mnt/oss/CPU-DEV/results/d13-fox-bf227b73/d13-fox.bundle` | 43921 | `b400e20d68b12f477105af33fb33f5ba2dc9f7c46aa2cdedd96cf87255326608` |
| `/mnt/oss/CPU-DEV/results/d13-fox-bf227b73/d13-review-reports.tar.gz` | 40253302 | `ce608dd1cc366b99ef57d9130ad58ea61249aa189235ddf037446384ea087255` |
| `/mnt/oss/CPU-DEV/results/d13-gold-bf227b73/d13-gold.bundle` | 19466833 | `ce3c186f50d9f39920c9878390c0fb64a3f4dc15024cfa9a379b438fb2fc4b78` |
| `/mnt/oss/CPU-DEV/results/d13-gold-bf227b73/d13-gold.zip` | 20097487 | `dbf6ccd447642196731a2d6453a22f1ae73bf7f1ee9dc837be24afbfd5c3cc36` |
| `/mnt/oss/CPU-DEV/results/d13-gold-bf227b73/d13-replay.tar.zst` | 80603020 | `62840f5fed584b82f744495d4cb78ff490199a280dd5eb7f79be23970330d719` |
| `/mnt/oss/CPU-DEV/results/d13-final-bf227b73/d13-v2-validation.tar.zst` | 302356855 | `ec083ecbe36925dda5f3de95c782bc9041bfac45f6238593b0ffac8e8b4ecb49` |
| `/root/orca/workspaces/CPU-DEV/d13-anime-recon/d13-fox/d13-local/blender/blender` | 139528840 | `17770914efce83e80882a787811930252589f7a6ad4f204a01bca2643f49fc0c` |

本地同名交付副本分别位于 `/root/orca/workspaces/CPU-DEV/d13-anime-recon/d13-fox/d13-local`、`/root/orca/workspaces/CPU-DEV/d13-anime-recon/d13-fox-review/d13-gold-local` 和 `/root/orca/workspaces/CPU-DEV/d13-anime-recon/d13-fox-review/d13-gold-local/d13-final`。原始材料的逐文件摘要另见下方清单。

本地大文件清单（含展开的运行、中断记录和依赖目录，单文件至少 10 MB）为 `/mnt/oss/CPU-DEV/results/d13-final-bf227b73/d13-large-files.tsv`，38615 字节，SHA-256 `d2e542370cbbe4ed95d7ab7f3e7f0ceb3ba6b487f7d57cea60d3fbada0335ca1`。
