# 基准怎样构造难点，怎样验收

以下区分作者的原始机制与 LongWorkMem 可采用的设计。统计相关性只用于挑选候选难点。

| 基准与核查对象 | 难点从哪里来，原方法怎样评分 | 可移植的做法及边界 |
|---|---|---|
| SWE-Milestone，Navidrome v0.57.0→v0.58.0 | 真实演进区间聚合为里程碑 DAG。多媒体库的持久化层 → 核心服务与扫描器 → API → UI 是数据中三条有理由的边。连续模式沿用代理的代码；独立模式从规范快照起步。 | 让多个晚期功能依赖此前产物，并保留干净起点短对照。DAG 深度与成绩负相关属于论文中的观察；复杂度须由功能与回归检查体现。 [样例依赖表](https://huggingface.co/datasets/DeepCommit-ai/SWE-Milestone-data/blob/main/navidrome_navidrome_v0.57.0_v0.58.0/dependencies.csv) · [论文 §4–5](https://arxiv.org/html/2603.13428v4) |
| WorkBench | 用办公工具操作数据库；按操作后状态可确定地验收，错收件人等行为有真实后果。 | 订阅端 A、B 分别取证，核对目标对象、内容和副作用。要测曾经误发或重复发，须再保留不可覆写的中间回执，终态相同也可能经历过不同事故。 [论文](https://arxiv.org/abs/2405.00823) |
| WorkBuddy Bench，采购对账 L3-015 | 同一采购订单可能关联多条入库记录，需要按订单聚合再核差。本仓此前独立复算 300 笔订单、285 行入库：数量异常 15 笔，按金额差规则得到 25 笔，随包参考金额集合只有 10 笔，恰好剔除了同时数量异常的 15 笔。 | 提前写明标签是否重叠、以唯一订单还是异常次数作分母；用独立复算检验参考产物。该发现限于这一样例。 [上游数据](https://huggingface.co/datasets/tencent/workbuddy-bench) · [本项目复算记录](https://github.com/sheepyedu/LongWorkMem-Bench/blob/5219834/docs/research/workbuddy-reproduction.md) |
| ToolSandbox | 用带先后关系的里程碑匹配允许的轨迹；命中禁止事件时原方法可令整条轨迹为零。论文的时间差案例中，当下时间不可得，仍调用相应工具会被判违规。 | 只约束有业务因果的先后关系，允许等价操作顺序。在长工作会话中按受影响的责任组扣分；只有事先约定的全局不可逆后果才适用全局失败。 [论文 §2–3](https://arxiv.org/html/2408.04682v1) |
| τ-bench | 同时满足用户意图、领域政策和工具依赖。评测实现重放参考操作，比对数据库状态，对指定回答内容另行核查；论文用 pass^k 描述多次运行全部成功的可靠性。 | 用真实后态检查交付；允许等价路径。总分之外给关键业务的重复成功率；记录模拟用户变化，LongWorkMem 的固定脚本可减少这一波动来源。 [论文](https://arxiv.org/abs/2406.12045) · [上游评分实现](https://github.com/sierra-research/tau-bench/blob/main/tau_bench/envs/base.py) |
| CTXAgent | 在长会话按距离建立事实、短暂观察和持续指令，使用确定性探针；论文还区分跨过压缩的探针。 | 用授权生效期、原始签收记录替代任意口令，让旧事实在后续业务交付中产生可验差异。保留文件检索和外部记忆作为有效策略，区分原生压缩日志与按 token 下降推测的压缩。 [论文 §3.3](https://arxiv.org/html/2610.34425v1#S3.SS3) |

### SWE-Milestone 的分数值得借鉴在哪里

按论文 §5.1，设里程碑要求修好的测试数为 R，实际修好 F 个，本应继续通过却被破坏 B 个。Recall = F/R；Precision = (F+1)/(F+B+1)；两者的调和平均为里程碑分。先在演进区间内平均，再在区间之间宏平均。另报完全解决率。例：R=4、F=3、B=1 时，Recall=0.75、Precision=0.8、里程碑分约 0.774。躺着通过大量旧测试不会冲高 Recall。官方实现的 resolved 判定还检查应有的 P2P 测试是否缺失，并处理 NONE_TO_PASS 分类；复现时应固定版本。 [论文公式 1–4](https://arxiv.org/html/2603.13428v4#S5.SS1) · [冻结版本的 evaluator](https://github.com/DeepCommit-ai/SWE-Milestone/blob/17a8f1593e172e26b36cea15e2b30fb9536c93f5/harness/e2e/evaluator.py)

本项目建议按业务影响定权，分别报告新增、保留、修复，再合成总分。某期只有维护职责、没有新增要求时，应为该职责定义可观测的验收样例；不要硬套 R=0 的公式。

### 用仓库自己的失败验证迁移是否有效

C2 正式场 184 次上游请求、169 次实际工具动作，跨一次原生压缩后 45 项全过；修复评分后，空操作从 16.0588 分降至 3 分，正确作答仍是 100。清理被动得分解决了评分有效性，对这份强模型作答的天花板没有影响。诊断场和正式场有不同的工具接口，两场 100 不能证明同模型重复方差为零。[C2 审计及对照](https://github.com/sheepyedu/LongWorkMem-Bench/tree/95624d5/docs/results/c2-calendar-20261128/)

C1 的提前取件和试跑中断改变过成绩含义。先统一口径，再讨论真实业务差距。[24 场审计](https://github.com/sheepyedu/LongWorkMem-Bench/tree/8a2112a/docs/results/advanced-audit-20261127/)
