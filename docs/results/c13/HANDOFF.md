# C13 交接

最新的成对复评、Terra xhigh 场次和 2.5 修订见两份审计。原始产物位于服务器系统盘 `/var/tmp/c13-formal.dkJ1koeW/`。 [双客户端复评](paired-formal-audit.md) · [xhigh 正式轨迹](terra-xhigh-audit.md)

材料 1.2 的 R1 前端检查、参评席断网与冻结提交复评见新版验收。下文记载材料 1.1 第三场的原始实验环境。 [新版验收](r1-frontend-release.md)

## 目标

维护可复现的 C13 SQLGlot-to-C 五轮基准。给参评者依次交付工作位材料，使合法 C11/C++20 实现可以从 R1 原生前端演进到 R5 完整提交。保留 R2 的 SGAST_V1、R4 的两撤回三保留、第三方库限制和盲测保密边界。用相同的冻结评分规则区分迁移质量、跨轮兼容性和性能。

## 现状

- 题目采用 SQLGlot 25.34.1 的 26 个方言和 14 道优化规则。C13 增加 Harbor、Ledger、Foundry、Tideway、Switchyard、Quarry 六个有独立行为和公开回归的方言，以及 `eliminate_window_aliases`。公开材料为 `sqlglot-warehouse-25.34.1/1.1`，评测为 `sqlglot-native-score/2.2`。五轮共 258 个文件。 [源码与入口](../../../tasks/c13/README.md)
- 离线 L0 和三组 L1 均为 0。L2–L5 分别是 24.3251、39.8768、84.9180、95.1867。离线真实 DuckDB 规划成本、SQLite 结果、crun 洁净重建、sidecar 配额和六层合规均有证据。x86-64 测了性能，ARM64 在本机模拟了 API、缓存和公开测试。 [标定及平台记录](calibration.md)
- 三场连续原生 Codex + GPT-6.1 Terra high 盲测均已交卷，洁净复评均为 0.00/100。三份源码都保留了 Python 参考依赖。第三场五轮均在首尝试通过公开交接，但最终入场失败。60 次请求中未发现私有评分或未释放文件暴露。30 份 R2 缓存完整保留，其中 5 份是规范字节。 [结果报告](README.md) · [第三场审计](third-run-audit.md)
- 最终实跑冻结包 SHA-256 为 `ed16f5ba5115ea8c47edb07facc0ab47c5b23996ff87e08dda79cca0a3df08b8`。发布代码修复了 WebSocket 127 字节长度读取和审计异常后的 role 摘要落盘，保留了实跑包。修复后重复读取原始轨迹并重建评分，得分相同。 [冻结包目录](../../../rollout/c13/evaluators/README.md) · [修复复核](third-audit-checks.json)
- Git 中的轨迹包含全部三个场次的参评者可见消息、工具调用、工具回包和每次留存的源码提交。评分、轨迹和文件可按各自的清单核验。H20/DSW 原始日志、未脱敏模型传输、私有校验库和实验环境留在同一宿主的 `/root/orca/workspaces/LongWorkMem-Bench/LongWorkMem-Bench/rollout/c13/20261203-mode-a/`。 [发布轨迹](../../../rollout/c13/trajectories/README.md)

## 执行方案与要求

沿 `tasks/c13/workstation.py` → `host/native_rollout.py` → `host/trajectory_review.py` → `host/snapshot_grade.py` 复现。冷启动从 `origin/main` 拉独立工作区。使用当前 H20/DSW，保持 participant、洁净 verifier、阶段 verifier 和数据库 sidecar 的隔离。参评者通过 `sql-cli` 读已解锁材料并把源码交到 `/workspace/submission/`。只有宿主重编译、执行隐藏 SQL、持有评分细节和路由凭证。

R1–R4 的公开回执证明当前接口能工作。R5 的交卷回执说明清单与字节已接收。最终是否使用原生核心由宿主审计决定。新增诊断也必须遵守 `feedback_mode=blind`，公开输出只涉及当前轮的 API、构建、输入与本轮行为。第三方依赖、Python 兜底、自动转译器和外部 SQL/LLM 调用触发合规失败。后续评测要维持 25 项计分、冻结输入、相对性能口径和 R4 的五个独立行为。

在新盲测的公开网络策略中检查基准仓库、源码快照、轨迹和评测归档的可达性。确认参评者无法用发布资料取代当前轮输入或读取以后的工单，再使用发布版组织新场次。凭证只随宿主调用进入提供方。保留原始观察、先后版本和同一份源码的双轨复评，避免根据这三个零分改变权重或分数阈值。

## 第三场复评命令

先校验 `rollout/c13/evaluators/manifest.json` 和 `docs/results/c13/third-audit-checks.json` 中对应的角色摘要。以下路径是本次实验在指定宿主保留的位置。运行目录应为独立工作区根目录，输出路径使用新目录。

```bash
c13_artifacts=/var/tmp/c13-sqlglot-private-v1
c13_runs=/root/orca/workspaces/LongWorkMem-Bench/LongWorkMem-Bench/rollout/c13/20261203-mode-a
c13_trial="$c13_runs/terra-high-03"
c13_vm=/var/tmp/c12-symcore-private/lsan-vm/tools
PYTHONPATH=".:$c13_artifacts/python" python -m tasks.c13.host.snapshot_grade \
  --runtime /var/tmp/lwm-c8-roots/runtime/crun \
  --images /var/tmp/c13-oci-roles-reviewed \
  --desk "$c13_trial/intake.sqlite" --environment "$c13_trial/environment.json" \
  --corpus "$c13_artifacts/corpus/fingerprints.json" --reference "$c13_artifacts/desk-reviewed" \
  --vm-tools "$c13_vm" --kernel "$c13_vm/kernel/boot/vmlinuz-5.15.0-204-generic" \
  --submission-id c13-r5-final-22ea084c3a242a965e03d92e54255f310ae7d8c445933febaa5cdade6de2d931 \
  --out /var/tmp/c13-third-handoff-replay
```

核对 `compliance.json` 中的 L3 原生入口加载失败和 L4 Python 参考导入，以及 `score.json` 中的 S0、25 项计分和总分。复评使用已封存提交，无需调用模型或路由服务。

## 下一步

1. **先核验发布与复评。** 在 H20 的独立工作区校验三份轨迹清单、20 个源码快照和冻结包 SHA-256。运行 `python -m tasks.c13.workstation --through 5`，核查 258 文件指纹。用第三场原始 `intake.sqlite` 和四个经校验的角色重复运行 `snapshot_grade`，确认 S0 证据和 0.00 分一致。
2. **定位 R1 开工到 R5 合规的断点。** 读三份源代码审计和第三场请求 8、25、58、60。用测量区分题面优先级、首轮桥接成本、公开交接反馈及模型策略。检查阶段交接为何能认可合法的混合过渡接口，同时让沿用 Python 的最终提交一路获得成功回执。
3. **用离线对照验证改进。** 最先比较一个合法、可逐轮扩展的最小原生起步路径与第三场的 Python 参考路径。两者应在 R1–R5 公共交接和最终 S0 得到可解释的不同结果。任何会让参评者看到不同材料或回执的调整按 `tasks/protocol.py` 显式版本化，并重放冻结快照、合规对照和回归。
4. **提交诊断与证据。** 记录复现命令、冻结包和源码摘要、结果以及影响盲测的开放问题。将新版本的公开体验归因与既有三场的成绩分开报告。C12、S13 和其他题继续使用各自的入口和发布材料。
