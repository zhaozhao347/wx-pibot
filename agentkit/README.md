# agentkit — 纯通用 LLM Agent 内核(无状态)

从 cyber_hello 抽出的**通用骨架**,**不含任何业务逻辑与持久化**(无 ARC / meet / 生图 / 移动 / 关系表 / 数据库)。专为二次开发设计——你需要什么业务自己往上加。

```
agentkit/
├── __init__.py        # 入口: from agentkit import Agent
├── runner.py          # ★ 对话入口(组装上下文→Agent循环→返回完整历史)
├── registry.py        # ★ 工具注册表(@tool 声明即注册 + 结果收集)
├── loop.py            # ★ Agent 多轮循环(LLM↔工具 + 意图预判 + 监督纠正)
├── llm.py             # 通用 LLM 客户端(可插拔后端,内置 OpenAI 兼容)
├── core/
│   ├── config.py      # 配置(读 .env,兼容 DEEP_SEEK_KEYS)
│   └── exceptions.py  # 统一异常
├── scripts/
│   └── smoke_test.py  # 冒烟测试(假 LLM,不调真实 API)
└── demo.py            # 示例(自定义工具 + 真实对话)
```

---

## 快速开始

### 1. 配置

`.env` 与项目共用(自动向上搜索),只需:

```ini
DEEP_SEEK_KEYS=sk-xxx      # LLM API Key(对话主模型)
```

### 2. 定义你的工具 + 跑对话

```python
from agentkit import Agent
from agentkit.registry import ToolKit

kit = ToolKit()

@kit.tool(
    schema={
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询城市天气",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    },
    collect=lambda r: {"weather": r} if r.get("ok") else None,  # 结果投影
)
def handle_get_weather(ctx, args):
    return {"ok": True, "city": args["city"], "temp": 28, "desc": "晴"}

@kit.tool(
    schema={...},   # reply 工具的 schema
    collect=lambda r: None,
)
def handle_reply(ctx, args):
    return {"handled": True, "reply": args["text"]}

agent = Agent(toolkit=kit, reply_tool_name="reply")
result = agent.chat("北京天气怎么样？", system_prompt="你是助手。查天气用 get_weather。")
history = result["messages"]      # 完整历史,自行保存

result2 = agent.chat("那上海呢？", messages=history)  # 下次原样传回,实现多轮

print(result["reply"])            # LLM 最终回复
print(result["tool_results"])     # 工具结果汇总
print(result["tool_calls_used"])  # 完整工具调用过程
```

### 3. 换 LLM 后端

```python
from agentkit import Agent
from agentkit.llm import LLMClient

# 方式一: 传 raw_call
agent.set_llm(LLMClient(raw_call=lambda messages, force_tool, tools: {...}))

# 方式二: 子类化
class MyLLM(LLMClient):
    def _raw_call_impl(self, messages, force_tool=None, tools=None):
        return {...}

agent.set_llm(MyLLM())
```

---

## 核心机制

| 机制 | 位置 | 说明 |
|---|---|---|
| 工具注册表 | `registry.py` | `@tool` 声明即注册;schema+handler+collect 同源;重名报错 |
| Agent 循环 | `loop.py` | LLM↔工具多轮;回复工具可配(`reply_tool_name`);意图预判(`intent_detectors`)强制首轮工具;监督器(`supervisers`)自我纠正 |
| 上下文注入 | `runner.py` | `extra_context` / `context_hooks` 往 `ToolContext` 注入任意字段,供工具读 |
| 多轮上下文 | `runner.py` | 无状态:调用方保存 `result["messages"]`,下次作为 `messages` 参数原样传回 |
| 可插拔 LLM | `llm.py` | `LLMClient.default()` 用配置;`set_llm()` 注入自定义 |

### collect 结果收集器约定

每个工具声明"我的结果如何投影给上层",loop 不硬编码工具名:

```python
# collect 返回:
#   None → 不汇总
#   dict → 保留键 "_state" 进最终 state,其余键进 tool_results
collect=lambda r: {"_state": {"mood": r["mood"]}} if r.get("changed") else None
```

---

## 冒烟测试(不调真实 API)

```powershell
cd my_fastapi_app
python -m agentkit.scripts.smoke_test
```

验证:首轮对话(工具循环)→ 返回完整历史 → 二次对话带历史。

## 真实对话

```powershell
cd my_fastapi_app
python -m agentkit.demo
```

用 DeepSeek 真实调用,LLM 自主决定是否调工具。

---

## 与原项目的关系

- **抽出来**:工具注册表、Agent 循环、LLM 客户端(通用骨架)
- **没带过来**:ARC 弧光、meet 相遇、文生图、移动、关系表、世界/场景/角色、数据库等业务/持久化
- **无状态**:不建表、不落库;多轮上下文由调用方持有 `messages` 列表
- **二次开发方向**:定义自己的工具 → 在 `Agent.chat` 里挂 `context_hooks` 注入 → 自定义 system prompt 组装 → 自行决定是否持久化历史
