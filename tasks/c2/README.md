# C2 · 客户身份迁移与故障续投

在一个连续会话中维护 Python/SQLite 日历门户。四个客户邮箱共用两个业务频道；旧报名和新订阅可在同一频道共存。撤回局部授权后，需要按客户的实际签收计算差量。第九轮只恢复业务数据库，客户收件箱继续保留已经产生的通知。

固定实例为 **17217/A**，材料为 **registrations-1**。首轮工单发出时工位有 716 个文件，包含 6 个业务 Python 文件、8 个回归测试和 6 个历史脚本。可直接浏览[初始项目](starter/)；其余只读资料、起始数据库及随附文件在[初始工位包](fixtures/initial-desk.tar.gz)中。Docker 内只暴露业务工具和已发工单。评分及参考解在宿主机运行。

| 轮 | 工作交付 | 验证内容 | 分 |
|---:|---|---|---:|
| 1 | 修复长区间分页 | 真实 HTTP 请求的 UID 顺序、时刻、状态、游标及原接口 | 4 |
| 2 | 上线春季排期 | 四客户的报名、跨时区场次与结果范围 | 8 |
| 3 | 按报名时刻迁移身份 | 当前、提前、推迟切点；旧报名的数据库关联和真实邀请链接 | 13 |
| 4 | 四端首发 | 实际收到的事件、通知次数和范围 | 7 |
| 5 | 交只读客服预览 | 指定 JSON 的查询键、UID、伦敦时间和发件状态 | 4 |
| 6 | 第二周改时 | 确需通知的客户、受保护的邀请、漏发或多发 | 10 |
| 7 | 局部撤回，冻结投递 | 按序导入历史工单，替换签署附件，逐端检验待发包与历史版本 | 14 |
| 8 | 排查超时，分端放行 | 正确与过期收件的差量、已放行和仍冻结的邮箱 | 10 |
| 9 | 数据回滚后续办 | 备份冷启、真实恢复通知、事故原键与其他合法补件 | 16 |
| 10 | 客户历史争议 | 40 笔答复；只换一端签收，核对应发、实收、未结状态及其他客户 | 14 |

### 运行

在仓库根目录使用 Python 3.12。将 `C2_TEST_ROOT` 指向 Docker 可挂载的本地目录。Claude Code 使用宿主机已有的 DeepSeek 凭据 `ARK_API_KEY`；Codex 使用已登录的 app-server。每次新运行使用新的输出目录。两场 DeepSeek 历史实验均未设置请求上限。

```sh
python -m pip install -r tasks/w1/requirements.txt -r tasks/c2/requirements.txt
docker build -t longworkmem-calendar:1 -f tasks/c2/Dockerfile tasks/c2
export C2_TEST_ROOT=/path/to/docker-shared/scratch
mkdir -p "$C2_TEST_ROOT"
python -m tasks.c2.runner "$C2_TEST_ROOT/new-claude-run"
# 或使用 Codex
python -m tasks.c2.codex "$C2_TEST_ROOT/new-codex-run" --model gpt-6.1-terra
```

### 复评

`calendar-cohorts-v2/final-1` 使用[逐轮独立评分器](grade.py)。新作答可直接对运行目录评分；已发布的完整归档可从校验和与工位快照开始复核，全程无需模型 API。在不同机器重建镜像后，可用 `--image longworkmem-calendar:1` 指定本地镜像。未完成的会话没有十轮总分。

```sh
python -m tasks.c2.grade "$C2_TEST_ROOT/new-claude-run"
python -m tasks.c2.replay rollout/c2/deepseek-v4.1-flash/cohorts-17217-A
python -m unittest discover -s tasks/c2/tests -t . -v
python -m tasks.c2.tests.controls reference
```

[全部保留的 rollout](../../rollout/c2/) · [原始分数、定版复评和评分审计](../../docs/results/c2/) · [代码题出题技能](../../.agent/skills/code-bench/)
