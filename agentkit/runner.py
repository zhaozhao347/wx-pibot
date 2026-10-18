"""无状态对话入口：组装上下文 → Agent 循环。

不依赖任何持久化。调用方自行持有历史消息列表（messages），
每次把「历史 + 新消息」交给 Agent，Agent 跑完循环后返回更新后的
完整消息历史（含 system / user / assistant / tool 全过程），
调用方保存后下次原样传回即可实现多轮。
"""

from __future__ import annotations

import logging
from typing import Callable, List, Optional

from agentkit.llm import LLMClient
from agentkit.loop import AgentLoop, IntentDetector, Superviser
from agentkit.registry import ToolContext, ToolKit

logger = logging.getLogger(__name__)

# 默认回复工具名（工具库里输出最终文本的那个）
DEFAULT_REPLY_TOOL = "reply"


class Agent:
    """无状态 LLM Agent：对话 + 工具。

    用法：
        agent = Agent(toolkit=my_tools)
        result = agent.chat("你好", system_prompt="你是助手")
        history = result["messages"]                       # 完整历史，自行保存
        result2 = agent.chat("再来一句", messages=history)  # 下次原样传回
        # result = {"reply", "state", "tool_results",
        #           "tool_calls_used", "usage", "messages"}
    """

    def __init__(
        self,
        toolkit: Optional[ToolKit] = None,
        llm: Optional[LLMClient] = None,
        *,
        reply_tool_name: str = DEFAULT_REPLY_TOOL,
        intent_detectors: Optional[List[IntentDetector]] = None,
        supervisers: Optional[List[Superviser]] = None,
        max_iterations: int = 5,
    ) -> None:
        self.toolkit = toolkit or ToolKit()
        self._llm = llm
        self.reply_tool_name = reply_tool_name
        self.intent_detectors = list(intent_detectors or [])
        self.supervisers = list(supervisers or [])
        self.max_iterations = max_iterations

    # ── LLM ──────────────────────────────────────
    def _get_llm(self) -> LLMClient:
        """懒构造 LLM：默认用配置；可注入自定义 client"""
        if self._llm is None:
            self._llm = LLMClient.default(tools=self.toolkit.get_schemas())
        return self._llm

    def set_llm(self, llm: LLMClient) -> "Agent":
        """注入自定义 LLM（测试 / 换后端用）"""
        self._llm = llm
        return self

    # ── 对话 ─────────────────────────────────────
    def chat(
        self,
        text: str,
        *,
        messages: Optional[List[dict]] = None,
        system_prompt: Optional[str] = None,
        context_hooks: Optional[List[Callable[[ToolContext], None]]] = None,
        extra_context: Optional[dict] = None,
        max_iterations: Optional[int] = None,
    ) -> dict:
        """发一条用户消息 → Agent 循环 → 返回更新后的消息历史。

        text: 用户消息
        messages: 之前的历史消息（无状态，调用方持有）。首次调用可省略。
        system_prompt: 系统提示，若提供则插入到消息列表最前。
        context_hooks: 可选，每个回调接收 ToolContext，可往 ctx 注入自定义字段。
        extra_context: 可选，直接以 dict 注入 ToolContext（等价快捷方式）。
        """
        msgs: List[dict] = list(messages or [])
        if system_prompt:
            msgs.insert(0, {"role": "system", "content": system_prompt})
        msgs.append({"role": "user", "content": text})

        # 组装工具上下文
        ctx = ToolContext()
        if extra_context:
            ctx.__dict__.update(extra_context)
        for hook in (context_hooks or []):
            hook(ctx)

        # Agent 循环
        loop = AgentLoop(
            llm=self._get_llm(),
            toolkit=self.toolkit,
            context=ctx,
            reply_tool_name=self.reply_tool_name,
            intent_detectors=self.intent_detectors,
            supervisers=self.supervisers,
        )
        result = loop.run(
            messages=msgs,
            max_iterations=max_iterations or self.max_iterations,
            tools=self.toolkit.get_schemas(),
        )

        return {
            "reply": result["reply"],
            "state": result["state"],
            "tool_results": result["tool_results"],
            "tool_calls_used": result["tool_calls_used"],
            "usage": result["usage"],
            "messages": result["messages"],
        }