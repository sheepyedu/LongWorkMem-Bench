# C7 · R1 small9 双轨复现

2026-12-14 在 CPU-DEV 按 `c7-small9/1` 完成三轮。基于 `f6301a408b1d4434c0153532906747ff4857bd44` 的评分器和既有 x86-64 校准库，只评 R1 的一个 4 分单元。下文 stock 在文件中记作 `baseline`。两种实现均通过原评分器逐请求比对。三轮中，anchor 在原评分器往返、算子计时和全进程加权成本上均胜出。

| 指标 | stock | anchor |
|---|---:|---:|
| 原评分器逐轮得分，满分 4 | 0 / 0.017414 / 0 | 3.5 / 3.5 / 3.544107 |
| 原评分器得分中位数 | 0 | 3.5 |
| 请求往返中位数 ms | 4.486524 | 0.193334 |
| 原生算子中位数 µs | 4233.0835 | 34.5755 |
| 全进程动态指令中位数 | 1,848,972,952 | 1,541,416,617 |
| 单轮最低权重覆盖率 | 99.99883% | 99.99859% |
| 加权成本中位数 | 934,776,197.250 | 788,715,174.083 |
| 加权成本极差 / 中位数 | 0.000016% | 0.000082% |
| 原生算子极差 / 中位数 | 1.1904% | 31.6004% |
| 含启动的计量开销倍数 | 8.999 | 9.877 |

原评分器请求往返中位数之比为 23.206，纯算子为 122.430，全进程加权为 1.185。全进程还执行 Python 启动、库导入、造样和校验，公共成本会压缩相对差距。加权成本越小越好，尚未换算为题目分数。此次未做全五轮 35 个单元的正式校准，也未验证跨机一致性。

同机另跑三轮，记录在 `repeat/`，未并入 `baseline/`。stock 和 anchor 的加权中位数分别变化 +0.000032% 和 −0.000007%，原评分器得分中位数为 0.025234 和 3.5。anchor 的请求往返中位数下降 10.78%。各指标排名不变。

## 复算与重放

以下命令均从本目录运行。仅复算 Git 记录时需要 Python 3.11+ 标准库。

```bash
python3 -B verify.py baseline
python3 -B compare.py repeat
python3 -B -m unittest -v test_controls
```

在另一台原生 Linux x86-64 机器准备本地 Docker、GNU tar、sha256sum、两个可用逻辑核及可绑定的本地可执行文件系统。容器需要支持 CPU 亲和性、内存限制和 Unix socket。物料由维护者单独交付，使用总入口解出的 assets 目录。将 `C7_PACKAGES` 指向本地下载目录，包含 `c7-runtime.tar.gz` 和 `c7-fixture.tar.gz`，合计约 259 MiB。无需挂载开发机目录、拉取镜像或安装 NumPy、SciPy、LLVM。输出 `OUT` 指向尚不存在的新目录。

```bash
export C7_PACKAGES="$HOME/c7-packages"
export OUT="$HOME/c7-replay-01"
python3 -B replay.py "$C7_PACKAGES" "$OUT" --worker 0 --judge 1
python3 -B verify.py "$OUT" --raw
python3 -B compare.py "$OUT" > "$OUT/comparison.json"
```

- 镜像和冻结物料按 `packages.sha256` 与 `fixture.sha256` 验证。缺少指定镜像 ID 时自动执行 docker load，会导入标签 `lwm-c7-c493:runtime`，需避免本地同名标签冲突。基线在 PAI DockerBoard 上运行，原生 Docker 使用同一脚本。开发机封装通过 setpriv 落实权限参数，封装启动耗时也包含在开销倍数中。第二台主机须独立报告 CPU、虚拟化、负载等条件。
- 逻辑核编号可按实际情况调整。基线 worker 用 6，judge 用 7。执行时错开其他压测。使用 Docker 离线网络、单 CPU 配额、单线程 OpenBLAS 与 OpenMP，探针内存上限 1500 MiB。运行脚本按实际环境建立只含本次控制库的临时 profile。该 profile 仅为单元诊断服务。
- 仅回传脱敏的 `receipts.json`、`histograms.json`、`summary.json` 和 `comparison.json`。保留本机原始直方图供授权复核。不要上传整个输出目录，其中包含受限二进制、主机名和本地运行记录。
- `compare.py` 会先校验两边记录和汇总。每项 `change_pct` 为 100 ×（复测中位数 / 本机中位数 − 1），`range_pct` 依次列出本机和复测的极差 / 中位数百分比。原分直接作差，避免零分分母。`rank` 报告中位数优胜者、平局或翻转，`anchor_wins` 报告逐轮胜数。校验成功只表示材料可复算。

## 计量和评分

1. 每轮依次运行 stock、anchor 原生进程，再运行同序 QEMU 进程，最后分别把两者作为候选交给原评分器。固定顺序会受时段负载影响。每项三次结果分别取中位数，保留逐轮记录。原评分器内部轮换请求顺序。
2. `ranklab-cpu-anchor90-v1` 使用原 `run_workers.py` 和 `judge90.py`。stock 候选沿用 `stock.py`，只改共享库挂载路径。anchor 候选使用原 R1 adapter。每次评分按 replay 31 生成一次预热和 12 个正式请求，计量常驻 worker 的 socket 往返。校验器按原公式重算各次候选成绩，使用配对对数比的中位数、1.05 等价带、锚点 87.5% 和满分倍率 1.5。表中往返是每次候选 12 项中位数再取三轮中位数。`wall_speedup` 则是评分器内 stock 相对候选的配对速度比。
3. 算子诊断只取 replay 31 的首个样本，种子向量为 `[414601,1,31,0,0]`。原生和 QEMU 都执行同一份 `sample.py`，注入同一实现的冻结库。输入为 144×208 uint8，3×3 全掩码，reflect 边界。进程预热一次，重复同一输入 24 次并逐次验证。输入 SHA-256 对像素字节和描述行拼接计算，输出对实际像素计算，同时校验形状和类型。`native_us` 只计 rank_filter 调用。固定 Python 哈希种子、OpenBLAS Nehalem 核及部分 NumPy 分派参数仍不能消除所有运行时分派差异。
4. QEMU 6.2 用户态 x86-64 Nehalem 与 `guestcount.c` 插件按指令编码累计整个客体 Python 进程，包含 libc 及输出，不含内核、宿主和计量插件本身。插件只适用于单线程单进程控制，不能推断并发、子进程或 I/O 行为。`overhead` 为每轮含 Docker 启动的计量耗时 / 原生耗时，再取中位数，包含模拟和直方图输出，排除离线统计。
5. 既有 v04 校准用 LLVM 14 x86-64 反汇编和 llvm-mca sapphirerapids 指令表的正 RThroughput 值，冻结 172,129 个编码的查表结果。跨机不扩表。紧凑直方图记录助记符首词、权重乘 12 的整数与动态次数，加权和按整数求和除以 12，保留三位小数。无正权重和表外编码计入 `unknown`，其中表外次数另列 `unseen`。覆盖率为 1 − unknown / total。基线每轮有 21,672 条无正权重指令，另有 stock 第三轮 5 条表外指令。该代理量没有直接的时间单位。

## 完整审计

基线另有 `c7-baseline-raw.tar.gz`，仅含六份编码级直方图。下面的复算在临时目录校验每份原始 SHA-256、重新分桶、核对紧凑表和汇总。它不启动 Docker。可选执行 `python3 -B freeze.py "$AUDIT/kit"`，用与基线一致的 Ubuntu libLLVM-14.so.1 校验编码、助记符和冻结权重的对应关系。

```bash
set -e
HERE="$PWD"
AUDIT=$(mktemp -d)
(cd "$C7_PACKAGES" && sha256sum -c "$HERE/packages.sha256" "$HERE/raw.sha256")
cp baseline/*.json "$AUDIT/"
tar xzf "$C7_PACKAGES/c7-fixture.tar.gz" -C "$AUDIT"
tar xzf "$C7_PACKAGES/c7-baseline-raw.tar.gz" -C "$AUDIT"
(cd "$AUDIT" && sha256sum --quiet -c "$HERE/fixture.sha256")
python3 -B verify.py "$AUDIT" --raw
```
