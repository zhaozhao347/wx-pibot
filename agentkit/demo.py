"""agentkit 使用示例：定义自己的工具 + 无状态对话。

运行: python -m agentkit.demo
"""

from __future__ import annotations

from agentkit import Agent
from agentkit.registry import ToolKit, ToolContext


# ── 二次开发示例：自定义工具 ──────────────────────

def build_tools() -> ToolKit:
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
        collect=lambda r: {"weather": r} if r.get("ok") else None,
    )
    def handle_get_weather(ctx: ToolContext, args: dict) -> dict:
        """工具能从 ctx 读取注入的上下文（如 user_id）"""
        city = args.get("city", "")
        user_id = ctx.get("user_id", "?")
        return {"ok": True, "city": city, "temp": 28, "desc": "晴", "for_user": user_id}

    @kit.tool(
        schema={
            "type": "function",
            "function": {
                "name": "reply",
                "description": "最终回复",
                "parameters": {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                    "required": ["text"],
                },
            },
        },
        collect=lambda r: None,
    )
    def handle_reply(ctx: ToolContext, args: dict) -> dict:
        return {"handled": True, "reply": args.get("text", "")}

    return kit


def demo() -> None:
    kit = build_tools()
    agent = Agent(toolkit=kit, reply_tool_name="reply")

    # 往 ToolContext 注入自定义字段（工具里可读）
    def inject_ctx(ctx: ToolContext):
        ctx.set("user_id", 42)

    # 首轮：带 system prompt，返回完整历史
    result = agent.chat(
        "北京天气怎么样？",
        system_prompt="你是助手。需要查天气时调用 get_weather。",
        context_hooks=[inject_ctx],
    )
    print("\n回复:", result["reply"])
    print("工具结果:", result["tool_results"])
    print("工具调用次数:", len(result["tool_calls_used"]))
    print("token 消耗:", result["usage"])

    history = result["messages"]

    # 后续：把历史原样传回，即可多轮
    result2 = agent.chat("那上海呢？", messages=history)
    print("\n第二轮回复:", result2["reply"])


if __name__ == "__main__":
    demo()