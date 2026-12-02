# 在火山方舟接入 DeepSeek V4.1 Flash

通过北京火山方舟调用 `deepseek-v4-1-flash-261017`。先验证一条推理请求，再用同一个模型运行本仓库的 3D 答题流程。 [方舟快速入门](https://docs.volcengine.com/docs/ark/quick-start?lang=zh)

## 1. 准备密钥和模型 ID

1. 在火山方舟控制台选中目标项目，创建或选用 API Key，并开通 DeepSeek V4.1 Flash。 [API Key 管理](https://docs.volcengine.com/docs/ark/api-key?lang=zh)
2. 在仓库根目录的 `.env` 中填入 `doubao_key=你的方舟密钥`。密钥留在本地。
3. 在模型列表核对完整 ID `deepseek-v4-1-flash-261017`。如果项目使用自定义接入点，直接调用时可填对应的 `ep-...` ID。 [模型列表](https://docs.volcengine.com/docs/ark/model-list?lang=zh) · [接入点说明](https://docs.volcengine.com/docs/ark/go-live-faq?lang=zh)

## 2. 先调通一条请求

从仓库根目录执行。示例复用现有的 3D Conda 环境，通过 OpenAI 兼容 SDK 检查模型 ID，再发一道简单算术题。SDK 会在基础地址后拼接 `/models` 和 `/chat/completions`。 [方舟 SDK 接入说明](https://docs.volcengine.com/docs/ark/compatible-with-openai-sdk?lang=zh)

```sh
../data/3d/env/bin/python -m pip install openai python-dotenv

../data/3d/env/bin/python - <<'PY'
from dotenv import dotenv_values
from openai import OpenAI

key = dotenv_values(".env", interpolate=False).get("doubao_key")
if not key:
    raise SystemExit("请先在 .env 中设置 doubao_key")

client = OpenAI(
    base_url="https://ark.cn-beijing.volces.com/api/v3",
    api_key=key,
    timeout=30,
    max_retries=0,
)
model = "deepseek-v4-1-flash-261017"
listed = any(entry.id == model for entry in client.models.list().data)
print("模型在列表中", listed)

result = client.chat.completions.create(
    model=model,
    messages=[{"role": "user", "content": "17 加 25 等于多少？只回答数字。"}],
    max_tokens=256,
)
print("实际响应模型", result.model)
print("回答", result.choices[0].message.content)
PY
```

响应模型为 `deepseek-v4-1-flash-261017`，且答案为 `42` 时，推理验证通过。

## 3. 接入 3D 答题端

仓库的 [方舟路由配置](../../tasks/d1/questions/ark.yml) 和 [3D 答题入口](../../tasks/d1/questions/__main__.py) 已设置为这个模型。入口会读取 `.env` 的 `doubao_key`，通过 DSH 调用方舟并记录每轮请求和回执。

先用第一条命令核对模型选项。开始正式评测时执行第二条，并使用新的运行目录。

```sh
../data/3d/env/bin/python -m tasks.d1.questions --help
../data/3d/env/bin/python -m tasks.d1.questions answer d01 ../data/3d/runs/d01-deepseek
```

正式结果中的 `manifest.json` 会记录答题路由与模型 ID。换模型时重新建立运行目录，方便比对分轮结果。

## 常见报错

| HTTP 状态 | 先查什么 |
| --- | --- |
| 401 | 密钥是否填对，是否属于目标项目和接口类型 |
| 404 `InvalidEndpointOrModel.NotFound` | 模型 ID 是否完整，目标模型是否开通，或项目是否有接入点权限 |
| 429 | 项目的请求频率或 Token 限额 |

普通方舟 API 使用 `/api/v3`。如果密钥来自 Agent Plan，按其文档选择对应地址和模型。 [错误码](https://docs.volcengine.com/docs/ark/error-codes?lang=zh) · [接入地址](https://docs.volcengine.com/docs/ark/integrate-third-party-tools?lang=zh)
