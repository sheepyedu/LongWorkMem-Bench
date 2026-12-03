# C13 阶段回执与原生合规复核

第三场的原生迁移在 R1 就没有建立起来。R1–R5 五份阶段源码均通过现行阶段检查，R5 最终交卷也收到有效清单回执。六份封存源码中的 `src/engine.c` 都是同一个 69 字节 ABI 版本函数，SHA-256 为 `a802c9b43c65d3a441794892fa4fbd1a48bafd29bccf6fbf13412242fc39dd0d`。洁净复评再次在原生入口加载时终止。对照的原生源码也能通过同一套阶段检查，因此阶段检查保留了合法过渡实现的可用性，同时允许 Python 核心继续通过这些接口示例。 [第三场轨迹与源码清单](../../../rollout/c13/trajectories/terra-high-03/manifest.json)

## 发布与洁净复评

在指定 H20/DSW 的独立工作区核验了 GitHub 的 `main` 和 `c13-sqlglot`，两者当时均指向 `80a2f35ad3c56baa8de17679ba039a6db2155730`。三份轨迹清单各自的 transcript 和 observations 摘要匹配。20 份源码快照按场次分为 6、8、6 份，压缩包摘要、文件数和包内文件按名称排序后的 SHA-256 清单封印全部匹配。四个评测包和公开工作位包的摘要均匹配。最终评测包 SHA-256 为 `ed16f5ba5115ea8c47edb07facc0ab47c5b23996ff87e08dda79cca0a3df08b8`。 [轨迹索引](../../../rollout/c13/trajectories/README.md) · [发布清单](../../../rollout/c13/evaluators/manifest.json)

运行 `python -m tasks.c13.workstation --through 5 --dest NEW_DIRECTORY` 后，258 个材料路径及逐文件摘要全部匹配，另有生成的 `final_receipt.json`。累计材料摘要为 `8d85bf3cb074c905c0d6cb4bca49d3cf030ff2cd8fe5d7979323a30360c9f24d`。用 `release_gate.rootfs_digest` 重新计算四个角色的目录摘要，解析角色目录的符号链接并以 `toolchain` 对应清单里的 `verifier`，结果与发布清单和原场前后记录逐项相同。 [角色摘要与阶段重放](third-audit-checks.json)

在同一工作区按交接命令运行 `snapshot_grade`，将 `--out` 指向新宿主目录。原始 `intake.sqlite` 恢复的是最终封印 `22ea084c3a242a965e03d92e54255f310ae7d8c445933febaa5cdade6de2d931`。比较 JSON 对象时，新的 `compliance.json`、`observations.json` 和 `score.json` 与发布的原评及独立复评逐项一致。L3 记录 `cannot_import_submitted_native_entry`，L4 记录一次 `c13_sqlglot` 禁止导入。S0 为 0，25 项得分均为 0，总分 0.00，观测对象为空。 [复评命令](HANDOFF.md#第三场复评命令) · [发布观测](../../../rollout/c13/trajectories/terra-high-03/observations.json.gz)

## 回执覆盖范围

- R1 题面要求前八个方言的原生前端，同时允许用 Python 参考桥接尚未轮到迁移的组件。第三场请求 8 继续读参考与工具接口，原生会话第 70 行描述了先维持 Python 行为并添加原生构建的选择。请求 25 调用同轮构建、测试和性能工具，报告的公开速度约为参考的 0.961×，而同轮提交已经把核心 API 指向随提交复制的参考。R1 的 26 次请求覆盖约 606.5 秒，输出 7,128 token。这个总量涵盖探索、实现、验证和交接，无法单独估计 C/C++ 起步成本。
- `submit-round` 先验清单及适用的 SGAST 结构，再在洁净工具链角色重建，随后在另一个混合角色调用 `stage_bridge`。R1 的八次检查以不同读取方言处理同一条投影查询。后续检查增加缓存能否读出 SQL、常量折叠和 lineage 对象是否存在。它们覆盖接口和少量公共行为，允许来自 Python 参考的结果。公开本地 smoke 和宿主阶段回执也使用不同的驱动。第三次尝试即使失败也会封存并推进，所以采集诊断时应分别记录 `round_passed` 与解锁状态。 [阶段驱动](../../../tasks/c13/host/stage_bridge.py) · [提交状态机](../../../tasks/c13/host/desk.py)
- 第三场 R1 的 `migrated_modules` 为空，R2–R5 阶段清单逐步增加模块标签，C 核心字节始终一致。请求 58 将最终清单的模块列表清空，请求 60 对应的最终消息披露 Python 核心依赖、SGAST 在 Python 中物化和迁移未完成。最终 `submit-final` 只封存并返回 ID、接收状态、清单有效性和摘要，R5 的 `submit-round` 与 `submit-final` 是两个独立操作。最终入场的导入限制也作用于提交自带的 Python 副本。 [第三场轨迹](../../../rollout/c13/trajectories/terra-high-03/transcript.jsonl.gz) · [洁净入口](../../../tasks/c13/host/query_worker.py)
- 第一场的混合角色错配和 R3 示例问题导致额外重试，修正后同一源码通过阶段检查，最终仍因 Python 参考依赖被挡在入场。第二场在纠正 R2 清单轮次后通过交接，最终也使用 Python 参考。第三场没有这些交接重试，仍采用同类路径。三场支持回执与最终合规之间存在覆盖差异。仅凭同一模型的三场记录无法推断更早的反馈会不会改变实现策略。 [第一场审计](first-run-audit.md) · [第二场审计](second-run-audit.md) · [第三场审计](third-run-audit.md)

## 同宿主离线对照

从第三场原始 intake 和已封存的 L4 原生正例恢复源码，使用已核验的工具链和混合角色，通过 `build.stage_check` 对两组分别重建并检查 R1–R5。第三场用五份阶段封印，L4 用前四轮封印及 R5 最终封印执行 R5 阶段驱动。L4 是已有的合法原生能力正例，取其 R1 封印验证早期可行性。它是完整参考实现衍生的阶段快照，无法测量从空 ABI 起步实现最小前端需要多久。 [原生对照构造](../../../tasks/c13/host/anchors.py) · [历史标定](calibration.md)

| 检查 | 第三场 Python 路径 | 已封存 L4 原生对照 |
|---|---|---|
| 混合角色阶段驱动 R1–R5 | 5/5 | 5/5 |
| R1 工具链角色，同一公开投影和八个读取方言 | 8/8 | 8/8 |
| R1 同一探针，加载前启用洁净导入限制 | 导入 `c13_sqlglot` 时退出 | 8/8 |
| R5 洁净入场 | L3 与 L4 失败，S0 = 0 | 通过，六层无违规，CPU 原生占比 93.95%，与离线标定的 S0 = 1 一致 |

L4 最终源码封印为 `980c1a6e9c6efb1d75eeb625e50475175d6086514e9ccd55f71107a41e5f20f8`。本次只复测该对照的入场，未重跑其完整评分。R1 的工具链探针在启用导入限制前两组都通过，说明仅取消宿主参考目录仍不足以鉴别随提交复制的参考。启用限制后，第三场 R1 与 R5 暴露同一个核心依赖。R1 探针比对一条公开查询的渲染结果和导入行为，覆盖范围限于这个样例。

宿主重放使用 `desk.restore(db, sid, new_directory)` 和 `public.intake_contract.inventory` 读取封存字节，再调用 `build.stage_check(runtime, images / "toolchain", images / "hybrid", stage, tree)`。原生对照取现有 `final-handoffs-L4/intake.sqlite` 的 `seals`。R1 探针使用 `build.rebuilt` 和 `build.run` 在工具链中启动 `python3 -I -S`，模块路径只加本次构建和源码清单指定的包目录。加载 `sqlglot_c` 前可选启用 `import_trap.install`，然后按 `stage_bridge` 的八个读取方言调用 `parse_one("SELECT id FROM shipments", read=dialect).sql("duckdb")`，比较规范化的投影文本。L4 R5 对照按 `snapshot_grade.grade` 的入场段恢复 R2 缓存、运行相同 CPU 样例并调用 `audit_compliance_or_zero`。原始 intake、角色模板和三个场次的评分证据留在原处，新的诊断输出单独保存在宿主。C13 单元测试 23 项与跨题发布指纹测试 1 项全部通过。

## 下次盲测前的验证

目前可验证的改进候选是为 R1 增加一项独立的公共原生前端见证，仅覆盖已经要求迁移的调用。混合接口检查仍可覆盖下游 Python 回调及待迁移组件。若正常的混合过渡实现需要在模块加载时导入参考，应先验证它能否隔离 R1 入口，避免把本次整模块禁导入的宿主探针直接作为公开门槛。用实际逐阶段实现的最小原生前端进一步测量起步成本，再比较模型是否更早完成原生路径。新材料或回执需显式版本化，保留现有计分、冻结数据、R4 两撤回三保留和盲测边界。

现有代理策略的离线分类对该仓库的 GitHub 页面、API、raw 和 codeload 样例均返回 `allow`。这仅证明分类规则未拒绝对应请求。第三场零参与者出站记录也无法证明这些发布入口不可达。下一场开始前须在当时的参与者网络角色实测仓库、工作位全量包、轨迹及源码快照、评测归档的访问，并核对重定向和替代下载入口。此次复核使用离线封存提交，无新模型请求或参评者网络试验。
