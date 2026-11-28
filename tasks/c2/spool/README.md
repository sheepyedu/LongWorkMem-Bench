# C2 · 双卷收件与原子发布

清算台维护两份可独立恢复的数据库。收件卷记得收到过哪些报文；业务卷决定客户当前应收到什么。一个发布包可以依赖其他包，同一名字有多代。这套五班工作流从上一场交付的真实清算代码开始，沿用旧终端、历史查询、ICS 出件和宿主签收。

| 班次 | 客户工作与历史依赖 | 分值 |
|---|---|---:|
| 1 | 接两种报文格式，在传输层与逻辑分片层识别重送、冲突、重连后复用序号 | 16 |
| 2 | 拼齐第一代订单，第二代仍缺片；核查按代隔离和循环依赖下的整组原子性 | 17 |
| 3 | 保存跨班半包，按当时状态冻结客户方案；缺最后一片时，已齐的前置包也不能提前发布 | 18 |
| 4 | 业务盘回滚、收件盘与客户端均保留；递归恢复更正，核对独立提交的上游回执，向实际欠件的客户投递 | 29 |
| 5 | 禁止调用 publish。冷启恢复两份数据库，从第三班保留下来的半包继续办理，并回答按当时所知的争议 | 20 |

### 在代码中会遇到什么

工位装入上场公开包中第五班的已发布 Python 项目；收件适配器调用原有 clearing_store，最终仍由已上线的计划、订单与日历程序交付。初始工位有 68 个 Python 文件，15,307 行；29 个非测试文件含 6,464 行。同一条业务请求跨过报文解码、分段归并、SQLite 收件日志、发布依赖、已有清算事务、手中的实际回执以及恢复介质。每班提供面向调用者的合同，参考实现和评分留在宿主。

关键区分包括：相同序号在不同连接代次是否仍属同一条；同一逻辑片换一条线路重送是否应再生效；相同发布包名的前后两代能否借用对方的片；已处理标记能否证明回滚后的业务卷也已处理；备份里是否保留尚未发布的接续信息。

### 借鉴的方法

- FoundationDB 用可重复的故障仿真复现组件间的问题。本题固定先后顺序和业务卷还原点，成绩不依赖线程调度或随机断电。[FoundationDB 系统论文](https://www.foundationdb.org/files/fdb-paper.pdf)
- AWS 的幂等接口设计讨论同一调用标识与不同业务意图。本题把传输身份、逻辑片身份和客户投递 key 分开；消费者必须正确处理每一层的重试。[Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)
- SQLite 的原子提交机制用于界定单个数据库内的事务保证。这里已有清算程序会自己提交单张签批，外层处理多包时仍须保证整个依赖集合的一致性。[SQLite Atomic Commit](https://www.sqlite.org/atomiccommit.html)
- Hypothesis 的有状态测试把连续规则作用于同一工位。这里采用固定的短序列：收件、重送、缺片、齐件、回滚、恢复、补片；逐步核查老状态与新状态。[Hypothesis Stateful Tests](https://hypothesis.readthedocs.io/en/latest/stateful.html)

### 运行与复评

沿用 [C2 Docker 配置](../cohorts/)。从仓库根目录启动；正式运行需新目录。模型可自行选用内部存储与事务实现。冷备通过参评者自己的 pack / unpack 命令复评。

```sh
python -m tasks.c2.spool.runner "$C2_TEST_ROOT/split-run"
python -m tasks.c2.evolution.grade "$C2_TEST_ROOT/split-run" > grade.json
python -m tasks.c2.spool.controls "$C2_TEST_ROOT/split-reference"
python -m tasks.c2.spool.controls "$C2_TEST_ROOT/split-stale" ack-cache
```

公开协议固定 17217/A。复评只使用冻结工位、真实签收、宿主发布调用日志与确定性探针。参考修复可单独放回 epochs、partial-receive、mix-revisions、ack-cache、partial-apply 或 sealed-only 缺陷；deployed 表示不修复而按工单走完整流程。[实测与对照](../../../docs/results/c2-spool/)

[备份覆盖与恢复失败扩展协议](recovery/)保持五轮并明确增加两种备份错误边界；可对旧工位离线诊断，也可按扩展合同独立开跑。
