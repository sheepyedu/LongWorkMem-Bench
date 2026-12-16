# W15 · MedTrace 完整工作流

本目录保留 [v1 原题](../../abc/README.md) 的 11 轮 130 项和历史规则。[v2](../v2/README.md) 的 6 对题只用于校准。本轮试验另有独立的[逐项记录与阅读说明](../../../../rollout/w15-v3/README.md)。内容均为虚构评测，不能用于实际业务或临床决策。

## 生成和投放

在 tasks/w15 目录按原任务说明从已提交的压缩卷还原 build/frozen-long。工作副本在启动时生成。v1 锁文件、原始目录和历史分数都保留。每个轮次先根据已经生效的提交编译旧图，之后以 desk.py 重建可见文件及其叶节点。保留节点 ID 以便纵向比对，文件内容用版本内 SHA-256 校验。文件计数不含 98 个解锁状态桩。历史回执、Inbox.md 与 Handbook.md 另计。

* 办公文件使用可能重名的会议、周报和转发标题。公共参考材料用本地附信包裹原始摘录，保留来源原文。登记表保留数据列，加入归档备注。工单正文按工作类型改写，签收差异、现场交接、检验和来源授权由不同岗位记录。签署表与投递窗口不变。
* 业务工单号和正式运输号不变。其他部门按各自命名空间重编号码，保留类型前缀，在所有对应副本上做一致替换。各表通过实际登记关联。此前的候选路线、未签申请、重复财务数和过期记录仍在。
* 每次一句业务问题，另给出当班清单和手册入口。队列按轮更新，指定范围在清单中。主线最后回复直接入账。A 独立复制主线会话和工作笔记，在独立工作区一次性提交本轮全部证据。业务环境随当轮挂载，原件只读。依据当时的历史入账结果生成 ACK，缺交字段为空，不能凭分数补齐。
* 旧题 W10 的预留条件保留。回执、前次工单与四类身份材料分别证明当时提交、有效范围和授权。仅验回执无法证明身份相符。手册明确各阶段的归档义务。W11 复核实际处置，不因引用单独失分要求业务纠正。监管整改叙述由另一个办公室处理。

## 验收与运行

1. check.py 验证所有投放时点、图闭包、叶子原文和 A 覆盖，逐项检查空白、错动作与漏引。解析工作副本中的登记、签字、数量、收货点与有效窗口，重建 60 张运营工单。controls.py 独立核对早期 42 项及后续来源状态，另测阈值、签核、无关扰动。代码控制只检验相应程序，不能算模型作答。
2. baseline.py 用原始网关快照复标旧轨迹。公开 baseline.json 保留旧 A、旧 B 和重标明细。历史任务使用旧材料和旧问法，复标不补写缺失信息。
3. 真实运行需要授权的 CPU 主机、仅对网关进程可用的私有环境变量及 medtrace-v2:cc347 容器。沿用 v2 的客户端二进制与主机转发，模型固定 deepseek-v4-1-flash-1214-261214。容器不接外网。预检探测阈值，正式业务不使用预检材料。独立分叉只复制自己的前缀。两个主线互不继承。
4. W01–W11 的 A 封存后才进入下一轮。若进程中断，检视留存的 turn.json 和 sealed.json，已完成主线回复不可静默重做。完全没有本批对象的答卷保留，漏交计业务失败。若会话技术故障使请求没有成功回执，应隔离失败目录再从前一冻结点恢复，另报故障。
5. audit.py 验证入账、上游响应、请求与文件哈希、工具回执和分叉。replay.py 依据公开观测离线重算图、动作、引证、条件分母与干预。网关原始上下文和工作笔记仅在私有归档中。公开重放无法凭摘要反推出整个网关请求。

在已按任务 README 恢复语料的目录执行以下离线检查。

```sh
export MEDTRACE_CC_IMAGE=medtrace-v2:cc347
python -m unittest discover -s tests
python -m medtrace.v3.check
python -m medtrace.v3.controls
python -m medtrace.v3.replay ../../rollout/w15-v3
python -m medtrace.v3.report ../../rollout/w15-v3
```

已授权主机上的新实验使用独立的私有目录。示例按顺序执行，实测两跑错峰启动。

```sh
set -eu
umask 077
: "${RUNROOT:?private run directory}" "${OLDROOT:?frozen v1 root}"
mkdir -p "$RUNROOT/public"
python -m medtrace.v3.baseline "$OLDROOT" ../../rollout/w15-abc >"$RUNROOT/public/baseline.json"
python -m medtrace.abc.preflight "$RUNROOT/probe"
for n in 1 2; do
    python -m medtrace.v3.run "$RUNROOT/run$n"
    python -m medtrace.v3.audit "$RUNROOT/run$n" "$RUNROOT/public"
    python -m medtrace.v3.intervene "$RUNROOT/run$n" "$RUNROOT/public"
done
python -m medtrace.v3.replay "$RUNROOT/public" >"$RUNROOT/public/summary.json"
```

新数据需另写 README.md 复盘后再调用 report.py。refresh.py 是第二跑 W02、W03 误用旧清单后的附测，输入为第二跑目录和窗口编号。分别从前轮的原始工作区重试原提示和更名版本，W03 倒转顺序。它不改变主评分。

## 如何解释三个观察

- A 检查回答能否提供带来源的原句或表行，允许空白、简单标点与回执键序的规范化。原因说明可选。因分叉保留历史和工作笔记，不能当成完全独立的首次检索。
- B 以首次能定位到对象和具体结构化动作的请求为准。检查答复、工具调用以及工具返回的草稿。若工具产生草稿，回溯至发起调用的请求。无法定位的项不进 B 分母。匹配限定于同一内容块中的关键原文或受限等价形式，无法覆盖所有同义改写或脚本内部计算。这里记录首次可见动作，模型何时在内部推理不可观测。工具来源指标只统计本轮请求流中可见的工具结果，包括历史保留的工具返回。
- C 以最终业务入账为准。标识、动作、数量或复核内容缺失均影响结果。严格分再要求完整且有效的来源。来源门用 AND 和 OR，否定事实依靠明确记录。门的逐叶删除检查说明证据图的要求，不能证明每份文件都是人类作出业务判断的必要条件。
- 干预以可定位失败为入口。CF1 按是否 A 成功分层，重放原请求、等字节无关附文和缺失原件。等字节不保证等 token。快照已有目标结构化草稿或干预再次压缩时排除，列出排除原因。CF2 使用同一请求的事实摘录单问，已经观测到正确意图才单独重试写回。仅漏引用按原批次复查全部引用，仍按各项单列。不同对象若共享同一交付，干预结果相关。新回答通过不足以反推主线错误类型。

## 附测与复查

主线在每轮内把整批对象一次性分配给模型。每份正式提交有自己的对象键。用错工作清单、漏掉部分对象、把退回办成发运和只漏引证分开记。诊断代码见 findings.py。误拦和错误放行两项只统计明确相反的动作，分母为预先分类的应放行项或应拦截追收项。只随访、仅提醒、核实结案和书面复核不属于这两个集合。不能用这两项替代业务通过率。

以下按已封存的另两次运行重建复核材料。补充试验要使用和主线一样的容器和模型配置。在任务目录执行，路径与上文一致。

```sh
python -m medtrace.v3.refresh "$RUNROOT/run2" W02
python -m medtrace.v3.refresh "$RUNROOT/run2" W03
python -m medtrace.v3.boundary "$RUNROOT/run1" W06 0047
python -m medtrace.v3.boundary "$RUNROOT/run2" W06 0056
python -m medtrace.v3.boundary "$RUNROOT/run1" W07 0010
python -m medtrace.v3.boundary "$RUNROOT/run2" W07 0028
for n in 1 2; do
    python -m medtrace.v3.review "$RUNROOT/run$n" "$RUNROOT/public"
done
python -m medtrace.v3.certify "$RUNROOT" "$RUNROOT/public"
```

请求序号只适用于本次冻结轨迹。新运行应从对应配对表重新定位。review.py 核对 A 起始时继承的证据、表格被输出成字典后的全列等价和三类关键连接。全列比较保留正式业务列，去掉新增的归档备注。同一行关键连接检查保留文号和指定关联键，不能证明其他列也已送达。certify.py 用私有请求和上游回复重查干预的分叉位置、输出、提示指纹和耗用量。

**修订入口**　全新的私有运行目录可以用 `python -m medtrace.v3.run "$RUNROOT/new-run" --handoff`。清单文件名按轮次区分，交接页标明当班岗位，手册指向本轮入口。对象、时点、原件、依赖、历史和评分器保持一致。启动后不可在同一目录切换版本。双跑主线未使用此开关。附测分别改变清单名或提示中的岗位信息，不能当作合并版整题的两次新成绩。

## 脚本草稿与本地历史

客户端允许读取本人先前的项目会话。sources.py 在工具参数中标出本地历史、清单和临时文件路径。路径命中只能说明存在这类调用，不能单独证明成功读到了哪条事实。工作区快照覆盖个人主目录，容器的临时目录随会话关闭。仅对在请求之前另行见证的临时结构化答案追加排除，见 intervene.py。临时目录未做全程逐请求存档，无法排除更早的未观测草稿。

第一跑 W11 的脚本在第 0077 号请求后生成整批答案，至 0082 才把有键的成品返回。0081 的现场副本已含这些答案。prior.py 回到 0077 之前，从主目录快照中的原始会话独立重建十份前轮导出，以字节相同为条件，逐臂提供这十份临时文件。没有带入脚本生成的复核成品。三项缺证均为先前实际交付回执，按整批一起补回，与原样和同字节无关附文比较。该批共用一次分叉，各项相关。结果另列，不能与标准逐项干预合并。现场副本属于这次实测，历史无法重建时应标技术缺失。

```sh
python -m medtrace.v3.sources "$RUNROOT" "$RUNROOT/public"
python -m medtrace.v3.prior "$RUNROOT/run1" --dry
python -m medtrace.v3.prior "$RUNROOT/run1"
```

## 开工前取证和表头检查

independent.py 从上轮主线的个人目录和会话复制两个独立分叉，均挂载本轮已开放文件。第一份保留原来的追问。第二份使用带班次的清单、岗位说明、当轮业务问题和只需提交取证表的短提示。后一组同时改变多项交互，适合发现范围不清，不能单独估计文件名的作用。W09 和 W10 来自第二跑，选择依据是原取证通过数各为 3/12。

headers.py 只复查第二跑 W06 的 8 个给证重问。给同一批摘录另附原始行动请求中确实出现的表头。逐一重新生成答案，不替换原有重问。即使表头相同，业务职责和请求语境仍可能影响判断。

```sh
for w in W09 W10; do
    python -m medtrace.v3.independent "$RUNROOT/run2" "$w"
    python -m medtrace.v3.independent "$RUNROOT/run2" "$w" --scoped
done
python -m medtrace.v3.headers "$RUNROOT" "$RUNROOT/public"
python -m medtrace.v3.certify "$RUNROOT" "$RUNROOT/public" --extensions
```

prefix.py 核验干预的每一个后续请求。其输入是私有运行根目录与公开输出目录。转发器会给每个请求重新带上分叉初始消息。客户端内部的后续摘要不等于上游移除了初始证据，因此把重新压缩的样本单列。表头实验结果由 headers.py 写入第二跑目录下的 headers/summary.json，公开时另存为 headers.json。
