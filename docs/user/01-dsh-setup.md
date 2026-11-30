# 从零配置 DSH Bench

Conda 安装运行器和评分所需的 Python 依赖。Docker 提供各题的工位。DeepSeek Harness（DSH）负责会话、API 调用和工具回传。

## 1. 新建 Conda 环境

先安装 Conda，并启动 Docker Desktop 或 Docker Engine。以下命令从 `LongWorkMem-Bench` 仓库根目录运行。

```sh
cd /path/to/LongWorkMem-Bench
conda create -n longworkmem-dsh python=3.12 pip -y
conda activate longworkmem-dsh
python -m pip install -r plugins/dsh/requirements.txt \
  -r tasks/w1/requirements.txt -r tasks/c2/requirements.txt -r tasks/s7/requirements.txt
mkdir -p runs
python --version
python -m plugins.dsh --help
```

插件依赖包含匹配的 DSH SDK 和运行时。若终端提示 `conda activate` 尚未初始化，运行下列命令后再激活。

```sh
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate longworkmem-dsh
```

## 2. 拉取基础镜像，按题准备工位

先拉基础镜像并构建 C5。只想确认安装时，准备 C5 即可。

```sh
docker info --format '{{.ServerVersion}}'
docker pull python:3.12-slim
docker build -t longworkmem-nightline:1 -f tasks/c5/Dockerfile tasks/c5
```

| 要跑的题 | 在仓库根目录执行 |
|---|---|
| W1、W5、W6，以及 W2、W4 的基础镜像 | `docker build -t longworkmem-office:1 -f tasks/w1/Office.Dockerfile .` |
| W2 | 先构建上面的 Office 镜像，再运行 `docker build -t longworkmem-tender:1 -f tasks/w2/Tender.Dockerfile tasks/w2` |
| W4 | 先构建 Office 镜像，再运行 `docker build -t longworkmem-release:1 -f tasks/w4/Release.Dockerfile tasks/w4` |
| C1 | 使用已拉取的 `python:3.12-slim` |
| C2 | `docker build -t longworkmem-calendar:1 -f tasks/c2/Dockerfile tasks/c2` |
| C3 | `docker build -t longworkmem-wind:liander-v2 -f tasks/c3/wind/Dockerfile tasks/c3` |
| C4 | 按下方的浏览器镜像命令准备 |
| C5 | 使用已构建的 `longworkmem-nightline:1` |
| S1 | `docker build -t longworkmem-circuit:en-v1 -f tasks/s1/Circuit.Dockerfile .` |
| S4 | `docker build -t longworkmem-s4:40 tasks/s4` |
| S5、S6 | 在宿主 Python 中运行 |
| S7 | 在宿主 Python 中运行，另需准备案例数据库和支持图像的模型 |

构建 C4 前确认有 `npm`。可以用 `conda install -n longworkmem-dsh -c conda-forge nodejs -y` 安装。

```sh
docker pull mcr.microsoft.com/playwright:v1.58.2-noble
build_dir=$(mktemp -d)
npm pack --pack-destination "$build_dir" playwright-core@1.58.2 typescript@5.9.3
cp tasks/c4/Dockerfile tasks/c4/browser.cjs "$build_dir/"
docker build -t longworkmem-c4:tide-1 "$build_dir"
```

S7 可用固定数据库和题目生成的示意 PNG 跑完整场。先准备一个独立目录。

```sh
python -m tasks.s7.prepare runs/assets/s7-db --database-only
```

W1 的正式评分还用宿主 LibreOffice 核对工作簿公式。若已在 macOS 的默认位置安装 LibreOffice，可设置 `export W1_SOFFICE=/Applications/LibreOffice.app/Contents/MacOS/soffice`。用 `command -v soffice` 可检查命令是否已在 PATH 中。[仓库运行要求](../../README.md)

## 3. 接上一个模型 API

**DeepSeek 官方路线。** 把模型变量设为账号可用的模型 ID。若终端尚未注入密钥，可用下列命令在当前终端输入。

```sh
printf 'DeepSeek API key: '
IFS= read -r -s DEEPSEEK_API_KEY
printf '\n'
export DEEPSEEK_API_KEY
export BENCH_MODEL='替换为实际模型ID'
python -m plugins.dsh c5 runs/c5-smoke --provider deepseek-official \
  --model "$BENCH_MODEL" --stop-after 2
```

**其他兼容路线。** 先复制示例，再把 `baseURL`、`apiKeyEnv`、`models` 换成服务实际值，并按模型填写上下文和输出上限。若保持示例名 `BENCH_LAB_KEY`，用同样的方法在当前终端输入并导出该变量。

```sh
cp plugins/dsh/providers.example.patch.yml runs/providers.patch.yml
```

编辑好配置后运行。

```sh
export BENCH_MODEL='替换为兼容服务的模型ID'
python -m plugins.dsh c5 runs/c5-lab-smoke --provider lab-chat \
  --providers runs/providers.patch.yml --model "$BENCH_MODEL" --stop-after 2
```

S7 要求模型支持图像输入和工具调用。在自定义兼容路线的对应模型条目下写 `input: [text, image]`。声明应和服务的实际能力一致。

短测结束后看 `runs/c5-smoke/dsh/run.json` 或对应实验目录下的记录。状态 `short` 和两班快照表示首条链路已跑通。下一步按板块逐题运行。[逐题运行手册](02-dsh-run-tasks.md)
