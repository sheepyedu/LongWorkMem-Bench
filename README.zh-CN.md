# LongWorkMem-Bench 中文指南

[English](README.md) · [按类别查题](benchmark/) · [测试指南](TEST.md) · [评测协议](docs/protocol.md) · [历史回放](rollout/)

LongWorkMem-Bench 用连续多轮工作检验智能体能否保留决策、遵守先前的约束，并在后续交付中处理遗留事项。各题按业务日、班次或回合推进，宿主根据对应截止时点的证据评分。参评任务使用英文。

新场次正式验收统一使用 [Linux x86-64 主机和原生镜像](docs/operations/linux-acceptance.md)。先执行 `python -m scripts.linux_preflight`，再按各题要求验证。保留 Linux ARM64 历史回放与必要兼容路径，分平台报告成绩。停止支持 macOS 评测。

## 选择题目

五类目录共收录 73 个入口，对应 72 个不同题号。点题号查看源码，点名称打开运行指南，点版本查看依据。

| 类别 | 入口 | 选择时需要注意 |
| --- | ---: | --- |
| [工作 W](benchmark/work/) | 16 | W12 为归档版，W13 的完整材料在外部仓库。当前没有 W14。 |
| [代码 C](benchmark/code/) | 18 | C11 分为 MetaSolver 与 OrbitCraft，两套协议与成绩分开保存。 |
| [模拟 S](benchmark/simulation/) | 17 | 按材料和评分版本复评。S7、S9 的专项诊断不覆盖旧版正式成绩。 |
| [三维设计 D](benchmark/design/) | 17 | D01–D17 是公开题号，D1–D9 是运行包。D09 属于 D1，D9 运行 D17。 |
| [游戏开发 G](benchmark/game/) | 5 | 各题使用不同的构建、显示与回放环境。 |

## 检查版本和运行环境

在仓库根目录用 Python 3.12 查询。以下命令仅查看本地文件。

```sh
python -m scripts.task_catalog --category work
python -m scripts.task_catalog --show C11-orbitcraft
python -m scripts.task_catalog --show D17
```

1. 先看输出中的 `guide` 与 `notes`，据此准备依赖和镜像。题目入选目录不代表该版本已经通过所有原生环境验收。
2. 按分题指南指定的工作目录完成离线对照和[回归测试](TEST.md)。例如 [W15](tasks/w15/) 需要进入分题目录校验并解包。宿主保管裁判、参考解和凭据，只向参评者提供指定工作区。
3. 每场使用独立输出目录，记录提交号、镜像标识、材料版本、计分版本和种子。复现旧成绩时使用原始清单，复评结果单独记录。
4. [批次运行](docs/operations/variance-batch.md)、[模拟题设计审计](docs/results/simulation-audit-20261213/)和[历史实验](rollout/)各有独立说明。

本地分类目录使用相对链接，源码保持在 `tasks/`。若当前文件系统无法显示目录链接，可直接打开各分类页上的源码路径与指南。

如需普通文件夹，在 Git 工作树运行 `python -m scripts.export_task_sources /path/to/LongWorkMem-tasks.zip`。压缩包按已提交版本归类，包含宿主裁判和参考解，仅供维护者使用。请在原仓库执行评测。
