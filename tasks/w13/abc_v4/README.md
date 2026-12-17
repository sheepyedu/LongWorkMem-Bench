# WallGuard · 开班双副本实验

[看中文报告](../../../rollout/w13-abc-v4/README.md) · [会审方案](https://github.com/sheepyedu/LongWorkMem-Bench/blob/183f3f1dd5eda462f9f41f3d2ef6e49455fe805d/docs/design/abc-v3-w13-w15.md) · [原始提案 #112](https://github.com/sheepyedu/LongWorkMem-Bench/issues/112)

## 从一张工单看两个岗位

第 5 班有通话申请。审批决定通话能否进行，会议监督决定谁来陪同。即使申请号相同，办完其中一件仍须办理另一件。第 14 班清单是 13 件听证事项，查的是截至前班的实际送达。看到收件计划不能代替核对送达簿。

1. `desk.py` 使用 14 班、121 项的业务档案，提供短工单、当班清单、操作手册和开放查档。`contract.json` 为裁判契约。一项是一件业务义务，可能依赖多份文件。一片叶是一项需要查证的事实，有时包含同表多行。所需文件按路径去重，任选来源保留在图中。第 14 班动态记录随真实主线生成。
2. `runner.py` 在**当班操作开始之前**复制上班主线留下的会话和工作区，分别挂载同一批只读资料。两边核对数据与可见目录指纹，允许在独立 scratch 做笔记和检索。取证员先独立工作，按清单行号交事实和文件编号，不提交业务。主线只继承前班主线，只办理本班操作。每班重新分叉。两个角色的交付要求不同。
3. `audit.py` 定位经办人首次提出具体动作或形成可观察草稿的实发请求。B 只查该次输入中的工具结果、投递和摘要。B1 汇总此前工具返回，另查本窗先前是否有某个单次请求曾经齐备。不能定位时留空。动作表达式、脚本动态计算和压缩中的自由改写可能超出检测范围。
4. `grade.py` 对 A 逐行检查来源与关键事实，对 B 检查单次输入，沿同一棵证据树聚合。除锚点与事实组合，还预登记完整表行字典、送达字段和有限同义条款。跨题拼接只作诊断。C 检查实际业务结果。目录修复看关窗名单，允许提前满足，须保留无关成员。关联动作还要检查替补安排或同班追回确认。其余义务要当班履行。严格分另查依据和必引，无效超额引用会使严格分失分。
5. `intervene.py` 只对存在已交动作且 B 可定位的失分项作对应干预。CF1 从同一决策前快照重放原样、等字节无关材料和补原件，按 A 分层。先前摘要或草稿已经给出建议时剔除，每臂检查有工具的后续请求前缀并记录旁题变化。CF2 对 B 通过而生效失败的项禁用工具单问，附表头、业务语境和原有证据，替换单项后按原状态重判。手续附测只允许更改引证和依据。后两者均保留同窗其他操作。无合格样本不报恢复率。

A 与主线可各自重读，不预设 A、B1、B 的大小顺序。只读校验、证据删除和替代测试检查的是契约，无法证明每条自然语言信息都不可替代。一次干预也不足以判定模型的内部推理过程。

## 复现

在 `tasks/w13` 目录运行。用公开数据重建自包含网页只需 Python。下列命令会更新报告目录内的衍生文件。

```bash
python -m unittest discover -s tests
python v4_report.py ../../rollout/w13-abc-v4
```

完整实验需要 Linux、[任务容器与重放镜像](../README.md)、Docker 和 Claude Code 2.1.347。为每次实验指定独立 POSIX 私有目录 `RUN_ROOT`、空发布目录 `DEST` 和可执行文件绝对路径 `CC_BIN`。在已授权的 Ark Messages 网关对 `deepseek-v4-1-flash-1214-261214` 做一次短探活，把无鉴权头的成功响应正文放入 `RUN_ROOT/probe.json`。仅对调用模型的子进程注入 `DEEPSEEK_API_KEY`。以下步骤会消耗真实模型配额。

```bash
umask 077
mkdir -p "$RUN_ROOT" "$DEST"
python -m wallguard.boundary "$CC_BIN" > "$RUN_ROOT/boundary.jsonl"
python -m abc_v4.offline "$RUN_ROOT" "$CC_BIN"
cp "$RUN_ROOT/offline.json" "$DEST/controls.json"
python -m abc_v4.runner "$RUN_ROOT" "$CC_BIN" 1
python -m abc_v4.runner "$RUN_ROOT" "$CC_BIN" 2
python -m abc_v4.audit "$RUN_ROOT"
python -m abc_v4.intervene "$RUN_ROOT" "$CC_BIN" CF2 documentation CF1
python v4_report.py "$DEST" "$RUN_ROOT"
```

## 冻结版本与发布复核

实际运行使用 [0f5d03a3](https://github.com/sheepyedu/LongWorkMem-Bench/commit/0f5d03a3d418f4ee6492ea4af19642d57f489dd7) 和 [试前校验值](../../../rollout/w13-abc-v4/controls.json)。用现版本从头启动新实验时应重新生成校验文件。发布复核的 [重放校验值](../../../rollout/w13-abc-v4/replay-controls.json) 独立保存。汇总时发现工作清单顺序与契约顺序不同，现先断言无重号和缺项，再按事项编号逐项比较判定。除该比较、导入整理和局部变量改名外，试前逻辑不变。

报告提供两项事后敏感性分析，均保留冻结主分。`A_key` 仅在键名精确等于来源 ID，首行只有该编号字段，且正文完整连续时补认。`B1_stdout` 和 `B_stdout` 逐字配对 shell 异常返回与实发工具消息，再沿原树判断。前者允许在行动之前已送达，后者要求行动请求中依然存在。`B1_extra` 和 `B_extra` 存放当时漏掉的证据切片。`history_check` 核对首次非摘要请求中最后一条当班指令之前的历史。`hearing.changes` 逐一修复旧动作，仅复算听证应答。`draft_check` 重放最早能解析的同对象动作。

公开数据不含完整客户端目录或密钥。报告可以用公开的两个运行文件和校准文件直接重建。原始实发记录和输入目录按项目权限保存。模型采样、工具调用顺序和压缩时间可能随运行变化。
