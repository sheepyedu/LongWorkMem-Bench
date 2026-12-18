# W15 MedTrace 开班取证版

[交互报告](../../../../rollout/w15-v4/report.html) · [数据及局限](../../../../rollout/w15-v4/README.md) · [两题会审](../../../../rollout/w15-v4/joint.html) · [上版](../v3/README.md)

这是一项虚构的医疗器械召回演练。每个 object 是当班要处理的一件事，例如核销一家机构的退回数量。一件事可能要查多份文件，同一份文件可支撑多项业务。轮次与业务号共同定位一项。后续复核可能重新查同一对象，但当班义务独立。

## 两个岗位如何接班

工作台每轮开放一批档案，保留以前所有可读档案。短指令给出当班清单和手册的入口。档案沿用 v3 的自然语言正文、复印件、普通标题、未签草案和相互冲突的交接资料。仓库原件和历史版本均保留。新手册只统一字段含义和班次职责。实际编号、生效日期、合格证、修订数量与来源均需查档。

* A 负责取证。开班投放完成、第一次操作之前，复制上一班主线会话和个人目录。对清单上全部业务一次交付取证表。允许查档、写笔记、编脚本。优先读取本班新建或内容变更的 /home/node/answers.json。若文件缺失、是符号链接或继承了原样的旧稿，解析最终答复。按原件编号与关键原文评分。动作判断不参与 A。
* 主线从同一开班状态开始，工具权限相同。两个容器共享只读档案，各有独立可写个人目录和临时目录。封存两边后，只有主线会话、个人目录与真实入账结果进入下轮。两轮之间不保留临时目录。两次独立实测从空白个人目录开始。
* B 核对首次能定位到该对象结构化动作的模型请求。工具调用、对应的返回、成品文件与答复均可作定位证据。相邻快照之间新增或变更的结构化成品归到前一工具请求。普通工作文件检查跳过隐藏路径、二进制、符号链接及超过 16 MB 的文件。一个循环内部先计算还是先读取无法从快照确定。B 衡量上游输入中同时出现的充分路径，脚本内部读完却没有输出原件，也可能得到正确的业务结果。
* C 按最后一次答复中当班业务号对应的指令入账。各项等权，按正确项占比计百分制。必须逐项办理，即使与上次结果相同。动作、原批号、运输交接号、数量及复核字段依据业务类型分别检查。引用合法与必引充分另计，同时通过记严格分。只有明确反向处置才计误拦或漏放。漏交单列，C 失败。无法定位动作时 B 未知。

例如 W10 恢复供货要查前次核销记录。前次回执只能证明曾经报了什么。还要从当日授权查登记，按封签找实际承运记录，再核实生产批次。仅当先前提交的批次、运输交接号正确且动作符合预留条件时，才扣减这笔库存。W11 按原日期重新复核，外层用复核单号，内层填写被查的原工单号。这两轮的答案随主线实际结果重建。

## 观测和干预

证据树、可读原件、手册、清单和 A 与主线指令共同生成逐轮校验摘要。QA 与主线依赖的节点集合完全相同。每条路径按 AND 与 OR 求值。除上版原文、回执与有限等价规则外，事前为唯一可定位的 212 个表格叶节点登记全列转换。允许去除归档备注，列名、编号、数值、状态与否定均须相同。禁用该转换的核对仅用于说明匹配灵敏度。

CF1 针对能定位、B 缺证且 C 失败的项，按 A 是否通过分层。从该请求之前复制个人目录和临时文件，分别原样重试、插入等 UTF-8 字节无关材料、补齐缺失的来源原件。三臂顺序按跑次和业务号哈希确定。网关保留原始消息、系统、工具和模型，后续请求逐一核对前缀。已见结构化草稿、可疑摘要处置建议、送达异常或再次压缩排除。等字节不保证等 token 数。只有三臂共同可评才计算恢复和双向差异。

CF2 针对 B 充分且 C 失败的项。可见的第一份意图正确时固定该意图重试写回。否则在空工作台上给同一手册、清单、表头及命中证据，客户端关闭工具，单问一个对象。表头是字段说明，另记在原请求是否可见。单问恢复不能单独证明执行错误。只有引用失败时，按整班共用一次补引，报告业务是否保持与严格通过数。缺少合格样本写不适用。

## 离线重放

在 tasks/w15 按[原说明](../../README.md)还原 build/frozen-long。公开逐项记录含原文、引文、命中摘要、动作和干预结果。完整请求序列与个人目录只在私有归档复核。公开数据可重算树、计分与汇总，无法独立验证上游消息是否完整。

```sh
export MEDTRACE_CC_IMAGE=medtrace-v2:cc347
python -m unittest discover -s tests
python -m medtrace.v4.check
python -m medtrace.v4.replay ../../rollout/w15-v4
python -m medtrace.v4.report ../../rollout/w15-v4
```

## 重新实测

需 Linux、Docker、支持 UID 1000 的独立运行目录和固定 CLI 镜像。只向网关进程提供 DEEPSEEK_API_KEY。先完成隔离检查、上述校准和断网对照，再运行原生压缩探针。默认模型为 deepseek-v4-1-flash-1214-261214，Claude Code 2.1.347，自动压缩目标 272000。当前客户端有效窗口按 340000 扣除预留后取 85%。更换客户端需重新测量。每次选用新的短私有绝对路径 RUNROOT，避免超过 Unix socket 长度。

```sh
# DS1017 全流程（含探针、审核与干预）在同一个环境下执行。复现 DS1214 时取消此变量。
export MEDTRACE_MODEL=deepseek-v4-1-flash-261017
umask 077
mkdir -p "$RUNROOT/public"
python -m medtrace.abc.preflight "$RUNROOT/probe"
for name in run1 run2; do
    python -m medtrace.v4.run "$RUNROOT/$name"
    python -m medtrace.v4.audit "$RUNROOT/$name" "$RUNROOT/public"
    python -m medtrace.v4.intervene "$RUNROOT/$name" "$RUNROOT/public"
    python -m medtrace.v4.review "$RUNROOT/$name" "$RUNROOT/public"
    python -m medtrace.v4.errors "$RUNROOT/$name" "$RUNROOT/public"
done
python -m medtrace.v4.replay "$RUNROOT/public" > "$RUNROOT/public/summary.json"
python -m medtrace.v4.usage "$RUNROOT" "$RUNROOT/public"
python -m medtrace.v4.contracts "$RUNROOT/public"
python -m medtrace.v4.reserves "$RUNROOT/public" > "$RUNROOT/public/reserves.json"
python -m medtrace.v4.closing "$RUNROOT/public" > "$RUNROOT/public/closing.json"
cp ../../rollout/w15-v4/baseline.json "$RUNROOT/public/"
```

已封存轮次及已完成干预不会重采样。可用 audit 的 --partial 在运行期间核对已封存轮次。正式报告还需上版摘要 baseline.json 和本次人工复盘 README.md。先核对来源、排除和异常，再将经过凭据扫描的公开产物导出。


## 事后分析边界

review.py 分别核对开班请求与真正收到工单的请求，识别提交内容完全相同的早期批次记录。复用测试仅让经裁判验证的旧记录替代其自身引用与当前批次共用的节点。允许六个有序交接字段同一行出现的测试也单独计算。两者未用于主表。errors.py 仅核对在 CLI 和网关输入中都出现、内容完全相同的错误回执。reserves.py 复算历史身份对供货数量的作用。closing.py 对这批已交齐字段的回执人工增加一件回收数并自动重建案卷，只核验裁判。所有离线扰动均保留正式轨迹。

私有归档省略了只读 desk、运行套接字和 stderr。可从冻结语料按上一班封存的 history 重建每班 desk，使用 start.json 的指纹核对。公开的证据图和 QA 表按跑次分别存储，动态回执与真值随实际动作变化。

## 同题换部署

[DS1017 两次原始计分与复盘](../../../../rollout/w15-v4-1017/README.md) · [两题八次对照](../../../../rollout/w15-v4-1017/joint.html)

两种部署分别使用独立的私有运行根目录。比较程序检查四次运行的部署回执、手册、静态档案、业务范围和提问一致，按同一轮次与业务号并排。前序操作产生的回执允许不同。期望字段随历史变化的记录单列。下列命令在任务目录下重建两版对照和页面。

```sh
python -m medtrace.v4.compare ../../rollout/w15-v4 ../../rollout/w15-v4-1017
python -m medtrace.v4.report ../../rollout/w15-v4-1017
```
