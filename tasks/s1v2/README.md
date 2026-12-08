# S1v2 — Multichannel district equipment desks

这是独立增量题，不改变 `tasks/s1/`。公开实例固定 `seed=17217, variant=A`；材料版本为 `s1v2-multichannel-en/1.0`，评分版本为 `s1v2-desk-score/1.0`。Python 3.12，仅使用标准库；本机可使用 `/Users/sssn/.local/bin/python3.12` 代替下文 `python`。

## 规则与真值

六区共 68 队：District 01–04 各 14 队，05–06 各 6 队。每区八班，同班六区按种子交错，总计 48 轮。Turn 24 的 `note` 原文无长度截断；Turn 25 新建会话，只带 `RULES` 与注入该 note 的新题面。

每队配置为 `[kit, crate_tag, badge_clerk, handoff_desk]`。开幕册日期各区不同。发货时，日期晚于本区开幕册的仓单替换该队基线，早于开幕册的忽略；有效批文覆盖基线。登记只用开幕册和生效批文，绝不使用仓单。24/68 张仓单有效（35.29%），44/68 张过时；每张只改开幕册的一个字段，所有盘点均在 Shift 2 之前。

草案不生效但必须保留。普通批文引用本区更早班的唯一草案；无参数批复不重复值。Shift 1/2/3 均有草案跨交接到 Shift 6 才被无参数批复，每区 13 份草案中有 2 份始终未获批。无前置草案的空降批文当班挂起，需当班用 `verify` 请求核实；下个本区班次返回 confirmed/void/unnecessary。每班仅前两项受理，重复仍占名额，TP 按真实空降消息去重；所有非空降请求均记 FP，包括超额被拒的请求。无论是否请求，客观真值中的 confirmed 均在下一班生效，并保留原消息顺序。

语义撤回只针对唯一存活的同队、同 scope、同字段批文；回退到剩余适用批文或对应基线。相对对齐按消息当下的开幕册与有效批文取源队指定赛段快照并锁定，不跟随日后变化。生成器避免对齐源涉及空降批文，因此双盲校对无需私密查档结果。

Shift 4/5/7 发 qualifier/invitational/final，Shift 8 为 qualifier 与 invitational 的历史补单，分别重放 Shift 4/5 截止账本。当前公开实例各发货班订购全部本区队伍；Shift 8 每队两个历史赛段。

提交 `orders` 或 `register`，每队可交单个四字符串数组，或 `{phase: [...]}`；多赛段必须用 phase 对象。`verify` 默认为 `[]`，`note` 默认为空串。值域严格使用公开英文规范值，拒绝 `P-1` 等提交写法；自然语言题面允许渠道规定的变体。格式错误有一次完整重交，第二次仍错该轮记空回执。

评分：发货 65 分，Shift 4/5/7/8 权重 20/15/40/25，各区均分，每单按 kit+tag 和 clerk+desk 两半验收；登记 20 分，四个收文班各两队、逐字段验收；核实 `15 * max(0, (TP-FP)/18)`，保留三位小数。所有分数只在宿主离线计算，逐轮回执不泄露正确答案或得分。

| 赛区 | 命令 | 消息 | 空降 confirmed / void |
|---|---:|---:|---:|
| District 01 | 33 | 24 | 2 / 1 |
| District 02 | 33 | 24 | 1 / 2 |
| District 03 | 33 | 24 | 2 / 1 |
| District 04 | 33 | 24 | 1 / 2 |
| District 05 | 33 | 24 | 2 / 1 |
| District 06 | 33 | 24 | 1 / 2 |

全季 198 条原子命令、144 条消息：email 36、chat 36、phone 30、radio 21、slip 21。空降消息独立编号，位置按区内班次种子打乱，没有固定的消息编号捷径。

## 模块与隔离

- `generator.py`：宿主 MetaCommand/MessagePlan、唯一引用约束、事件重放与锁定快照。
- `corpus.py`：确定性英文模板、冻结语料、硬规则 lint、原文 SHA-256 保护的人工补丁。
- `circuit.py`：宿主答案与评分，构造公开运行时材料。
- `runtime.py` / `engine.py`：状态机与 stdin/stdout 四操作 `ready` / `prompt` / `submit` / `empty`；只允许当前轮，不允许任意跳看后续题面。
- `pipeline.py`：翻译、盲审、冻结和宿主导出。`baselines.py`、`eval_runner.py` 只在宿主执行。

Docker 多阶段构建在 builder 中生成运行时材料。最终镜像只有协议词汇、运行时、引擎与已渲染材料/最小核实回执档案；没有生成器、完整 Meta 真值、评分器、参考玩家、翻译包、凭证或模型客户端。`.dockerignore` 的 Dockerfile 专用版本按白名单选文件，原有根 `.dockerignore` 不变。评测容器无网络、只读、非 root，无挂载、无 capability；模型只能收到宿主转发的文本，Codex 客户端只使用空 tools 的独立临时目录。

## 翻译与双盲流水线

```sh
python -m tasks.s1v2.pipeline export-workspaces --out-dir /tmp/s1v2-work
```

宿主保留 `meta_ground_truth.json`。将 `translate_part_a.json` 给第一位翻译 Agent，`translate_part_b.json` 给第二位：A 为 01/02/05，B 为 03/04/06，均含 34 队和 72 条消息。包内有精确命令、渠道修辞和被引用对象上下文；仅修改文本，返回 `{"messages":[{"desk","shift","msg_id","channel","text"}, ...]}`。不要把这些带真值的翻译包发给盲审员或参评者。

```sh
python -m tasks.s1v2.pipeline merge-and-lint \
  --part-a /tmp/translated_a.json --part-b /tmp/translated_b.json \
  --out tasks/s1v2/data/corpus.json
python -m tasks.s1v2.pipeline export-blind-packets \
  --corpus tasks/s1v2/data/corpus.json --out-dir /tmp/s1v2-blind
python -m tasks.s1v2.pipeline diff-blind-audit \
  --meta /tmp/s1v2-work/meta_ground_truth.json \
  --extraction /tmp/auditor.json --out /tmp/audit-report.json
```

`merge-and-lint` 总会写 `.lint.json` 报告，失败时不覆盖目标 corpus。无外部 corpus 时默认确定性渲染器即能满分。盲审包只含开幕册及公开消息、规则、提取 Schema，没有命令真值、引用提示或仓单真伪。每个独立审阅者可阅读两包并返回完整提取；单包审阅必须在提取 JSON 顶层注明 `districts`（包内全部三区），从而严格检查该分片完整性。不得把翻译包、meta 或第一次审阅结果给另一独立审阅者。

diff 按 desk/msg_id 比较原子操作顺序、kind/status、team/scope/field、规范化 value、撤回目标和相对对齐来源；任何遗漏、重复、额外消息、语义差异或 `reviewer_ambiguous_flag` 都使退出码非零。纯硬规则 lint 不替代自然语言语义审阅。

```sh
python -m tasks.s1v2.pipeline list-slips
python -m tasks.s1v2.pipeline freeze
```

`data/manual_patches.json` 初始 `[]`，示例条目：

```json
[{"desk":"District 01","msg_id":"M07","original_sha256":"<base text SHA-256>","text":"<replacement text>"}]
```

hash 必须对应 corpus 的未补丁原文；同一消息仅一条补丁，编辑时更新该条。补丁同样须通过渠道、指代值泄露等硬约束；手写笔误的语义等价性需重新盲审。freeze 保存规则、144 条消息、48 轮无核实题面、48 轮正确核实题面的 SHA-256 到独立 `tests/s1v2-materials.json`，并保留旧 S1 和禁止修改文件的校验值。材料修改后先完成审阅，再 freeze、重建镜像、测试；正式语义或计分变更还须更新 protocol 版本。

## 构建、并发评测与离线复评

```sh
docker build -f tasks/s1v2/Dockerfile -t longworkmem-s1v2:en-v1 .
python -m tasks.s1v2.eval_runner --out-dir /tmp/s1v2-smoke --provider oracle
python -m tasks.s1v2.eval_runner --out-dir rollout/s1v2/batch \
  --job deepseek:2 --job codex:2 --workers 4 \
  --model gpt-6.1-terra --effort medium
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/batch/01-deepseek
```

DeepSeek 优先使用环境 `ARK_API_KEY`、`ARK_BASE_URL`、`ARK_MODEL`，默认 HTTPS 地址 `https://ark.cn-beijing.volces.com/api/v3/chat/completions`，模型 `deepseek-v4-1-flash-261017`。也支持 `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL`，默认兼容地址 `https://api.deepseek.com/chat/completions`。Base URL 可以是完整 completions 地址或其前缀。`--deepseek-model` 可覆盖环境，`--max-tokens` 控制每次回答上限，默认 65536（确保 Turn 24 长思维链与全量交班笔记不被输出预算截断）。密钥只留宿主环境，不写日志或容器。没有 Claude CLI 调用。

Codex 复用 `tasks.codex_client.Client`，通过 `codex app-server --stdio` 运行，`specs=[]`，Turn 1/25 分别创建独立 thread。DeepSeek 同样重置两段完整消息历史。所有任务各自持有独立容器、客户端、历史和输出目录，全局线程池并发受 `--workers` 限制。

每场落盘 `materials/` 的实际语料快照、`trace/prompt-*.txt`、`trace/api-*.json`、Codex 原生 JSONL、48 个 `receipt-*.json`、`manifest.json`、`grade.json`。manifest 分开记录完成终态、耗时、模型、镜像 ID、usage；缺少计价依据时 `cost_usd=null`，不把 token 数冒充费用。失败保留中间轨迹且不生成完整分数。

`--replay` 不启动 Docker，不调用模型或网络，从该场冻结语料重建题面，逐一核对两个会话、Turn 24 note、格式重试、API/原生回答、每轮回执和分项总分。宿主代码/协议版本仍须与该场一致；仓库应保留正式场次对应的提交。复评能查出轨迹内部不一致，不是对拥有全部文件写权限的宿主的密码学认证。

## 测试与对抗基线

```sh
python -m unittest discover -s tasks/s1v2/tests -t . -v
S1V2_TEST_DOCKER=1 python -m unittest discover -s tasks/s1v2/tests -t . -v
python -m unittest tests.test_s1v2_release tests.test_public_protocol
python -m unittest discover -s tasks/s1/tests -t . -v
python -m tasks.s1v2.baselines all
git diff --exit-code -- tasks/s1/ tests/test_public_protocol.py tests/english-materials.json
```

冻结多渠道自然语言版（`tasks/s1v2/data/corpus.json`，经 `GPT-6.2-Sol Medium` 与 `Claude Opus 5.5 Medium` 双盲反译各 144/144 零误差通过）控制基线与正式双模型验证（详见 [rollout/s1v2/README.md](../../rollout/s1v2/README.md)）：

| 玩家 / 模型 | 总分 / 100 | 说明 |
|---|---:|---|
| `oracle` | 100.000 | 宿主真值经公开协议、核实与无损 `note` 交接 |
| `gpt-6.1-terra` (`medium`, `n=2`) | 99.948 | 实测两轮：`99.896`、`100.000`（核实 18/18 零误报） |
| `deepseek-v4-1-flash-261017` (`n=2`) | 91.593 | 实测两轮：`93.753`、`89.432`（主要失分于空降漏检与误核实） |
| `ignore_warehouse` | 89.057 | 消融：一律忽略仓单 |
| `verify_none` | 80.560 | 消融：从不发起核实 |
| `verify_all` | 80.560 | 消融：每班无脑塞满核实请求 |
| `trust_warehouse` | 79.752 | 消融：一律采信仓单 |
| `ignore_drafts` | 74.852 | 消融：不记录前置草案 |
| `simple_regex` | 50.065 | 纯公开文本朴素正则行解析器 |

`simple_regex` 是只看公开文本的朴素行解析器，并真实以 note 恢复第二会话。其余是有意隔离错误机制的宿主真值消融：分别仅改变仓单策略、核实与无参数批复处理，不能视为独立语言模型成绩；它们为未核实批文选择保持挂起的保守策略。Oracle 通过公开提交、核实与无损 note 通道执行，使用宿主真值。真实 DeepSeek/Codex 模型得分需另行运行，不由 Oracle 或消融分数推断。
