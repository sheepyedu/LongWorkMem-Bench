# G1 · Greenhouse Defense（温室防线）

模型通过分轮工单开发一款原创网页塔防游戏。玩家用阳光部署植物，抵挡分路进攻。题库覆盖完整开发、规则修订、存档兼容及缺陷修复。

[金标准成品与离线玩法](gold/) · [实机截图](gold/screenshots/) · [验收结果](gold/REPORT.md)

## 题库

| 题号 | 难度 | 目录 | `--case` | 主测内容 |
| --- | --- | --- | --- | --- |
| G1-D1 | 入门 | [日间](cases/day/) | `core` | 一键做出 5×9 草坪、阳光、植物卡、僵尸波次与割草机 |
| G1-D2 | 进阶 | [夜间与泳池](cases/night_pool/) | `night-pool` | 一键或 6 轮扩展，无自然阳光、蘑菇、墓碑和 6×9 泳池 |
| G1-D3 | 高阶 | [长程](cases/campaign/) | `campaign` | 10 轮演进，按授权改植物，重新打开旧存档 |
| G1-D4 | 进阶 | [指定修复](cases/repair/explicit/) | `fix-explicit` | 按清单修复 18 个已知缺陷 |
| G1-D4 | 高阶 | [自主排障](cases/repair/discovery/) | `fix-discovery` | 根据玩家反馈发现并修复同一批缺陷 |
| G1-D5 | 进阶 | [无尽](cases/endless/) | `endless` | 同一局推进 10 波，保留布阵和升级，检查 3 倍速碰撞 |

日间、修复和无尽使用 `--mode one-click`。夜间与泳池也支持 `progressive`，旗舰题默认进行 10 轮。新增题型时，在 `cases/` 下建独立目录，放入题目元数据、工单和验收规则，再登记到题库。植物数据、浏览器探针和快照流程由各题共用。

## 准备镜像

从仓库根目录运行。下载固定版本的依赖后可断网构建。评分镜像由宿主使用。

```sh
DATA="$(cd .. && pwd)/data"
CONTEXT="$DATA/g1/build"
mkdir -p "$CONTEXT" "$DATA/g1/runs"
docker pull mcr.microsoft.com/playwright:v1.58.2-noble
cp tasks/g/g1/{Dockerfile,browser.cjs,preview.cjs,inspect.cjs} "$CONTEXT/"
curl -fsSL https://registry.npmjs.org/playwright-core/-/playwright-core-1.58.2.tgz \
  -o "$CONTEXT/playwright-core-1.58.2.tgz"
docker build --network none --target participant -t lwm-g1-pvz:2 "$CONTEXT"
docker build --network none --target grader -t lwm-g1-pvz-grader:2 "$CONTEXT"
```

## 运行与复评

每次使用新目录，将 `MODEL` 换成实际模型名。

```sh
python -m tasks.g.g1.cases
python -m tasks.g.g1.run preview "$DATA/g1/runs/day-preview" --case core --mode one-click
python -m tasks.g.g1.run preview "$DATA/g1/runs/pool-preview" --case night-pool --mode progressive
python -m tasks.g.g1.run control "$DATA/g1/runs/reference-a" --case campaign --control reference
python -m tasks.g.g1.run replay "$DATA/g1/runs/reference-a"
python -m tasks.g.g1.run live "$DATA/g1/runs/live-a" --case campaign --harness codex --model MODEL
python -m tasks.g.g1.run live "$DATA/g1/runs/short-a" --case campaign --mode isolated-turn \
  --start 8 --prefix-run "$DATA/g1/runs/reference-a" --harness codex --model MODEL
```

手工提交依次使用 `preview`、`seal`、`release` 和 `finish`。参评容器提供 `greenhouse-preview`，一键题可用 `milestone` 记录 M0–M3，最终提交记为 M4。

## 旗舰题怎么评分

固定种子是 `17217`。W02 授权 A 版改 Frostvine，B 版改 Rootmine。两版 W08 工单完全相同，评分只允许改各自授权的两项数值。宿主在 W03 实际玩到第 2 波并保存游戏，W09 检查能否带着旧规则继续玩。单跑 W08 时由 W07 快照启动，并附上原授权。

30 项检查按工程与启动（15 分）、规则与状态（55 分）、界面与可玩性（30 分）计分。逐项结果和浏览器证据留在运行目录，可加 `--visual-frames` 保存盲评画面。评分版本为 `g1-score/2`，早期试跑目录应使用其原版本复评。

| 对照参数 | 模拟场景 |
| --- | --- |
| `reference` / `blank` | 参考交付 / 空交付 |
| `fixed_target_shortcut` | A/B 两版都改 Frostvine |
| `overwrite_legacy_save` | 用赛季规则覆盖旧档 |
| `dead_code_only` | 减速与跳跃代码没有接入玩法 |
| `ui_overlap_fault` | 顶栏挡住草坪格 |
