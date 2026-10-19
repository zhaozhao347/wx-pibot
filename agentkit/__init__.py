"""agentkit — 纯通用 LLM Agent 内核(零业务逻辑、无状态)

不含任何持久化与业务逻辑。调用方自行持有历史消息列表(messages)，
每次把「历史 + 新消息」交给 Agent 即可，多轮上下文由调用方负责。

- 工具注册表   @tool 声明即注册(schema + handler + 结果收集)
- Agent 循环    LLM ↔ 工具 多轮交互
- 上下文组装   system prompt + 历史 + 动态注入
- LLM 客户端   OpenAI 兼容接口

用法:
    from agentkit import Agent
    agent = Agent()
    result = agent.chat("你好", system_prompt="你是助手")
    history = result["messages"]
    result2 = agent.chat("再来", messages=history)
    # result = {"reply", "state", "tool_results", "tool_calls_used", "usage", "messages"}
"""

__version__ = "1.0.0"

from agentkit.runner import Agent
from agentkit.reply import ReplyAgent

__all__ = ["Agent", "ReplyAgent"]
