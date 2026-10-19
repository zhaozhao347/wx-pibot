"""reply 工具：把「多段文本回复」收敛为一次强约束的工具调用。

LLM 必须调用 reply 工具，参数由 API 按 schema 校验：
- 不再依赖 response_format / 手写 JSON 解析；
- 模型无法用「沉默的纯文本」蒙混过关（不调工具就拿不到回复）；
- 调用方只拿到 List[str]，空内容自然退化为 []。

与 runner/loop 的关系：reply 工具名即 reply_tool_name，命中后循环终止；
intent_detectors 在首轮把 tool_choice 强制指向它。
"""

from __future__ import annotations

from typing import List, Optional

from agentkit.llm import LLMClient
from agentkit.registry import ToolKit
from agentkit.runner import Agent

REPLY_TOOL_NAME = "reply"

REPLY_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": REPLY_TOOL_NAME,
        "description": "把最终的回复文本交回调用方。messages 中的每条文本会按顺序发送给用户。",
        "parameters": {
            "type": "object",
            "properties": {
                "messages": {
                    "type": "array",
                    "minItems": 1,
                    "items": {"type": "string"},
                    "description": "要发送给用户的文本消息，按发送顺序排列，至少一条。",
                }
            },
            "required": ["messages"],
            "additionalProperties": False,
        },
    },
}


def _clean_messages(raw: object) -> List[str]:
    """把工具参数里的 messages 归一化成非空字符串列表。"""
    if not isinstance(raw, list):
        return []
    return [text for text in (str(item).strip() for item in raw) if text]


def build_reply_toolkit() -> ToolKit:
    """只含 reply 一个工具的 ToolKit。"""
    kit = ToolKit()

    @kit.tool(name=REPLY_TOOL_NAME, schema=REPLY_TOOL_SCHEMA)
    def handle_reply(ctx, args):
        return {"reply": _clean_messages(args.get("messages"))}

    return kit


def _force_reply(_messages: List[dict]) -> str:
    return REPLY_TOOL_NAME


class ReplyAgent(Agent):
    """强制调用 reply 工具、只返回纯文本列表的 Agent。

    用法：
        agent = ReplyAgent()
        texts = agent.reply("你好", system_prompt="你是助手", messages=history)
        # -> ["第一条", "第二条"]
    """

    def __init__(
        self,
        llm: Optional[LLMClient] = None,
        *,
        max_iterations: int = 2,
    ) -> None:
        super().__init__(
            toolkit=build_reply_toolkit(),
            llm=llm,
            reply_tool_name=REPLY_TOOL_NAME,
            intent_detectors=[_force_reply],
            max_iterations=max_iterations,
        )

    def reply(
        self,
        text: str,
        *,
        system_prompt: Optional[str] = None,
        messages: Optional[List[dict]] = None,
    ) -> List[str]:
        """发一条用户消息，返回待发送的文本列表（无有效内容时返回 []）。"""
        result = self.chat(text, system_prompt=system_prompt, messages=messages)
        reply = result.get("reply")
        return [str(item) for item in reply] if isinstance(reply, list) else []
