# C13 · 材料 1.2 离线验收

新版使用材料 `sqlglot-warehouse-25.34.1/1.2`、交接接口 `sql-desk-blind/2` 和评分器 `sqlglot-native-score/2.2`。R1 洁净重建后运行公开前端检查。参评者可在工位上用同一程序复现失败。每种首轮方言各有两条投影查询，覆盖 `parse_one`、`Expression.sql` 和 `transpile`。检查记录这些调用里执行的 Python 参考代码，允许初始化时为后续组件加载参考。完整迁移仍由 R5 入场和 25 个评分项评估。 [题目入口](../../../tasks/c13/README.md) · [公开检查](../../../tasks/c13/public/frontend_check.py)

## 阶段交接

在同一台 x86-64 DSW 主机上，使用 Ubuntu 24.04、Python 3.12 和 crun 1.8.1，在独立工具链角色重编译源码，再用混合角色运行两个版本的公开交接。表中的 R1 结果来自同一份源码。 [阶段驱动](../../../tasks/c13/host/build.py)

| 封存源码或对照 | 1.1 的 R1 | 1.2 的 R1 |
|---|---|---|
| 公开启动模板 | 通过 | 失败 |
| 最小 C 投影控制，后续优化器仍导入 Python 参考 | 通过 | 通过 |
| L4 原生参考 | 通过 | 通过 |
| L5 原生参考 | 通过 | 通过 |
| 第一、二、三场的 R1 源码 | 三场均通过 | 三场均失败 |

最小 C 控制通过 16 个样例。单独把 `transpile` 接回 Python 参考后，16 个样例均报告参考调用。固定返回第一条投影会在八条配对输入上失败。这个控制实现的语法限于投影和可选的简单过滤，不能用于估计完成整个 R1 所需的工时。 [最小控制与回归](../../../tasks/c13/tests/test_frontend.py)

第三场的冻结源码在两个版本上都通过 R2–R5 的公开交接。把它的 R1 源码交给 1.2 收件服务时，前两次失败留在 R1，第三次失败封存并解锁 R2。提交最小 C 控制首尝试即通过并解锁 R2。对两组重放相同请求 ID，回执逐项一致。L4 和 L5 在 1.2 下重新生成了各自的 30 个缓存，首尝试通过 R1–R4，并通过 R5 阶段检查。 [第三场源码清单](../../../rollout/c13/trajectories/terra-high-03/manifest.json)

## 冻结材料与洁净评分

复验了三份轨迹清单、20 个源码封存和五个发布包。用三场的公开快照各自重建独立 intake，再以归档的指纹库和新建的洁净角色执行 `snapshot_grade`。三场均在入口加载时触发 L3 和 L4，S0 为 0。每场的评分、观测和合规三份 JSON 与发布的原评和复评逐项一致，总分都是 **0.00/100**。这些复评使用重建的环境清单。 [轨迹索引](../../../rollout/c13/trajectories/README.md) · [冻结评测包](../../../rollout/c13/evaluators/README.md)

L4 和 L5 的 R5 原生入场也通过了六层合规检查，本次采样的原生 CPU 占比分别为 91.58% 和 90.00%。两组只重跑了入场和交接，完整评分见归档标定。 [原始评分标定](calibration.md)

1.2 工位共 259 个文件，累计 SHA-256 为 `f9dacfb6413c26eaac204dd99ea141dcf766983a34c0c7a56a9a7751beb0a973`。1.1 的 258 个文件及五轮指纹可逐字节复现，累计 SHA-256 为 `8d85bf3cb074c905c0d6cb4bca49d3cf030ff2cd8fe5d7979323a30360c9f24d`。两版 R2–R5 发放的文件逐字节相同。 [工位指纹回归](../../../tests/test_c13_release.py)

## 离线参评席

在 crun 的实际参评者角色中以 UID 1000 运行网络检查。角色仅有 `lo` 接口，直接连接返回 `ENETUNREACH`，环境中无代理变量，公开服务目录无出站代理 socket。九项带重定向跟随的访问均在 DNS 阶段失败，HTTP 状态均为 `000`。检查覆盖仓库页面、Git、GitHub API、全量工位、已发布源码和评测归档。原生会话启动时在接入提供方前执行此检查，并封存结果。 [网络检查](../../../tasks/c13/host/participant_network.py)

184 核主机上的 DuckDB 演练进程曾在 2 GiB 地址空间上限下于退出时崩溃。将演练进程固定在一个可用 CPU 后，角色预检通过。DuckDB 与 SQLite 对同一公开聚合各返回 17 行，结果摘要一致，参评镜像通过全部 537 项上游测试。 [角色预检](../../../tasks/c13/host/probe_environment.py) · [演练进程](../../../tasks/c13/host/sidecar.py)

使用 crun 1.31 和原生 Codex 0.173.0 跑通了一次五轮离线会话。六次模拟提供方请求看到的材料数依次是 181、205、225、247、259、259。五个终端进程均进入复核，暴露检查为零，四个角色的前后摘要一致。最终收件状态与宿主 intake 一致，测试提交保留了启动模板和无效的 R5 清单。工位网络检查也在真实会话角色中再次通过。材料 1.2 尚需正式模型盲测来测量反馈对实现策略的影响。 [原生会话入口](../../../tasks/c13/host/native_rollout.py) · [轨迹复核](../../../tasks/c13/host/trajectory_review.py)

## 复现

从仓库根目录运行以下命令可核验材料指纹和编译最小 C 控制。本次在提供 DuckDB 1.1.3、编译好的当前原生参考和已组装 Python 参考后，运行并通过了全部 28 项 C13 测试与两项材料指纹测试。

```sh
python -m tasks.c13.workstation --through 5
python -m tasks.c13.workstation --through 5 --material sqlglot-warehouse-25.34.1/1.1
python -m unittest tasks.c13.tests.test_frontend tasks.c13.tests.test_participant_network tests.test_c13_release -v
```

公开轨迹的每份源码可按各自 `manifest.json` 读取并校验。用 `public.intake_contract.inventory` 读取解包源码，再调用 `host.build.stage_check`，通过 `material` 参数选用原版或新版交接检查。正式盲测的冻结入口和离线原生会话命令见题目说明。 [宿主入口](../../../tasks/c13/README.md#calibration-and-blind-native-sessions)
