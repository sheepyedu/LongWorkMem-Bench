# 在第二台机器复核 C6 和 C7

针对 [#13](https://github.com/sheepyedu/LongWorkMem-Bench/issues/13) 的小规模试验，协议 `cpu13/1`。目标是用完全相同的程序比较两台独立宿主，检验计量可重复性、排序和实际延迟。基准代码为 `f6301a408b1d4434c0153532906747ff4857bd44`，本分支只增加实验文件。正式评分规则保持不变。

## 机器 A 的实测记录

2026-12-14，原生 Linux x86-64 指令集，云端共享 Intel Xeon，DockerBoard 28.1.0，overlay2。worker 绑逻辑核 6，judge 绑核 7。使用仓库的权限适配脚本，另有模型评测并行，共享负载和底层磁盘型号未受控。基线和同机复跑各 3 轮，以下取首组的中位数。复跑不充当独立机器。

| 控制项 | stock | anchor | stock / anchor |
|---|---:|---:|---:|
| C7 原评分器 small9，满分 4 | 0 | 3.5 | — |
| 原评分器请求往返 | 4.486524 ms | 0.193334 ms | 23.206 |
| 原生算子 | 4233.0835 µs | 34.5755 µs | 122.430 |
| 全进程加权成本 | 934776197.250 | 788715174.083 | 1.185 |
| 含启动的计量开销 | 8.999 倍 | 9.877 倍 | — |

- [C7 方法与逐轮分](c7/) · [原始回执](c7/baseline/receipts.json) · [紧凑直方图](c7/baseline/histograms.json) · [汇总](c7/baseline/summary.json) · [同机复跑](c7/repeat/summary.json)。两份实现三轮均答对，排名相同。全进程包含启动、导入和校验，公共开销使相对差距大幅缩小。只测 R1 的 small9，无法外推至 35 单元或将加权比直接换算成题目分数。
- [C6 分阶段记录](c6/) · [原始样本](c6/local.json) · [同机复跑](c6/repeat.json)。每轮 128 批、每批 64 条，重启和 WAL 校验 3/3 通过。提交中位 517.909 µs，P99 为 914.368 µs，重启至首读 188.979 ms。P99 三轮极差为中位数的 61.76%。只查运行时记账和存储，未做 300 MiB 正式校准，无正式得分。

## 在机器 B 运行

1. 选择另一个物理节点。可用不同机器上的云实例，保留调度或管理员确认。相同宿主换容器、CPU、账号或 Docker context 均不满足。无法确认时记录「宿主待核实」。不公开节点 ID。
2. 使用原生 Linux x86-64 与本地 Linux Docker，存储驱动 overlay2。需允许绑定目录、Unix socket、CPU 亲和性、内存和交换空间限制。至少两个可绑逻辑 CPU，建议分属不同物理核，预留 4 GiB 内存和 3 GiB 可执行本地磁盘空间。使用 Bash、GNU tar、coreutils、Python 3.11+ 标准库。无 GPU 和模型 API 需求。仅计数子试验使用包内固定 QEMU，墙钟测试和系统必须原生运行。
3. 检出交接 Issue 指定的提交。向维护者取 `cpu13-kit-v1.tar`（325355520 字节），内容为两份 Docker 镜像、计时器、冻结算子与计量工具、A 的 6 份原始直方图。用 [kit.sha256](kit.sha256) 确认整包。无需访问 A 的文件系统。缺包请报告，禁止重编译替代。使用未占用的本地路径，避免空格、冒号和过长的 Unix socket 路径。
4. 在仓库根目录执行以下命令。最后两个参数是 worker 与 judge 的逻辑核号，示例假设 0 和 1 可用。已有相同镜像 ID 会复用，标签冲突会停止。普通 Docker 直接执行。若在 PAI DockerBoard，按平台配置使用 [仓库适配器](../../scripts/variance_docker.py)，说明启动方式。

```bash
set -e
docker info --format '{{.OSType}}/{{.Architecture}} {{.Driver}} {{.ServerVersion}}'
grep Cpus_allowed_list /proc/self/status
lscpu -e=CPU,CORE,SOCKET
OUT="$HOME/cpu13-b"
bash docs/cpu-reproduction/replay.sh "$HOME/cpu13-kit-v1.tar" "$OUT" 0 1
python3 -B docs/cpu-reproduction/assess.py "$OUT/records"
```

## 如何判定

以下阈值在 B 运行前给出，用于这次探索。三轮只支持描述性分析。

| 检查 | 条件 |
|---|---|
| 一致性 | 固定包、输入、输出、环境组件、全部回执、原始直方图和汇总通过校验。C6 与 C7 的 worker、内核和 CPU 型号相同。 |
| C6 | 三轮请求、应答、WAL、重启后读取、libc 主线程、工作线程和已等待子进程的 CPU 记账检查全通过。逐项记录延迟差，不设跨机延迟上限。 |
| C7 覆盖率 | 两机两实现每轮有正权重的动态指令占比均 ≥ 99.99%。 |
| C7 稳定性 | 每机每实现加权成本的三轮极差 / 中位数 ≤ 0.5%。每实现两机加权中位数差的绝对值 / A 中位数 ≤ 1%。 |
| 排名 | 两机每轮 anchor 的加权成本、原生算子时间和原评分往返均低于 stock。两机 anchor 的原分中位数均更高。 |

- 查看 `assessment.json`。仅当 measurements 为 PASS 且独立宿主已另行确认，才能报告本次跨机试验通过。FAIL 时按 failures 报告首个不满足项，保留全部数据。技术错误或环境不匹配导致无报告时标记不可比。已确认的错误输出单列正确性失败。禁止挑选最佳轮次或改阈值重试。
- 在 Issue 回传环境摘要、负载、确认方式、提交与包哈希、判定、两实现原分和差值、开销与偏差、C6 各阶段及尾延迟。允许共享审核过的 records 与 assessment.json。将 review.tar.gz 私下归档并提供 SHA-256。不要上传整个工作目录、绝对路径、主机名、私有镜像或凭据。
- 仅复算 Git 记录不依赖 Docker。以下命令在本目录执行。

```bash
set -e
sha256sum --quiet -c reference.sha256
python3 -B -m unittest test_assess
(cd c6 && python3 -B -m unittest test_control && python3 -B check.py local.json repeat.json)
(cd c7 && python3 -B -m unittest test_controls && python3 -B compare.py repeat)
```
