"""通用 Agent 循环：LLM ↔ 工具 多轮交互。

机制（全部通用，无业务）：
- toolkit          工具注册表（schema + collect）
- context          ToolContext 开放依赖注入
- reply_tool_name  哪个工具的输出作为最终回复（默认 "reply"）
- intent_detectors 意图预判 → 第一轮强制某工具（tool_choice）
- supervisers      无工具调用时注入纠正提示，重新调 LLM（自我纠正）
- collect 保留键 "_state" 进最终 state，其余键进 tool_results
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict, List, Optional

from agentkit.registry import ToolContext, ToolKit
from agentkit.llm import ToolCall

logger = logging.getLogger(__name__)

# 意图检测器: (messages) -> tool_name | None
IntentDetector = Callable[[List[dict]], Optional[str]]
# 监督器: (messages) -> 纠正提示 str | None
Superviser = Callable[[List[dict]], Optional[str]]


class AgentLoop:
    """ReAct 循环：LLM ↔ 工具 多轮交互，直到任务完成。

    用法：
        loop = AgentLoop(llm=llm_client, toolkit=kit, context=ToolContext(...))
        result = loop.run(messages, max_iterations=5)
    """

    def __init__(
        self,
        llm: Any,
        toolkit: ToolKit,
        *,
        context: Optional[ToolContext] = None,
        supervisers: Optional[List[Superviser]] = None,
        intent_detectors: Optional[List[IntentDetector]] = None,
        reply_tool_name: str = "reply",
    ) -> None:
        self.llm = llm
        self.toolkit = toolkit
        self.context = context or ToolContext()
        self.supervisers = list(supervisers or [])
        self.intent_detectors = list(intent_detectors or [])
        self.reply_tool_name = reply_tool_name

    @staticmethod
    def last_user_text(messages: List[dict]) -> str:
        for m in reversed(messages):
            if m.get("role") == "user":
                return m.get("content", "")
        return ""

    def run(
        self,
        messages: List[dict],
        max_iterations: int = 5,
        *,
        tools: Optional[List[dict]] = None,
        intent_detectors: Optional[List[IntentDetector]] = None,
        supervisers: Optional[List[Superviser]] = None,
    ) -> dict:
        """执行 Agent 循环。

        返回:
            {"reply", "state", "tool_results", "tool_calls_used",
             "usage", "status", "messages"}
            messages 是带上了完整工具交互过程的最终消息列表（可落库）
        """
        collected_state: Dict[str, Any] = {}
        collected_tool: Dict[str, Any] = {}
        final_reply = ""
        total_tokens = 0
        corrected = False
        tool_calls_used: List[Dict[str, Any]] = []
        intent_detectors = self.intent_detectors if intent_detectors is None else intent_detectors
        supervisers = self.supervisers if supervisers is None else supervisers
        if tools is None:
            tools = self.toolkit.get_schemas()

        force_tool = self._detect_intent(messages, intent_detectors)

        for iteration in range(max_iterations):
            logger.info("Agent循环 第 %d/%d 轮", iteration + 1, max_iterations)

            raw = self.llm.call(messages, force_tool=force_tool, tools=tools)
            force_tool = None
            if isinstance(raw.get("usage"), dict):
                total_tokens += raw["usage"].get("total_tokens", 0)

            tool_calls: List[ToolCall] = raw.get("tool_calls") or []

            # 追加 assistant 消息（含 tool_calls）
            assistant_msg: dict = {"role": "assistant", "content": raw.get("content", "")}
            if tool_calls:
                assistant_msg["tool_calls"] = [tc.to_api_dict() for tc in tool_calls]
            messages.append(assistant_msg)

            # 无工具调用 → 监督纠正 / 终止
            if not tool_calls:
                if not corrected and supervisers:
                    for sv in supervisers:
                        hint = sv(messages)
                        if hint:
                            corrected = True
                            messages.append({"role": "system", "content": hint})
                            break
                    if corrected:
                        continue
                final_reply = raw.get("content", "").strip() or "（沉默不语）"
                break

            # 执行工具
            should_stop = False
            for tc in tool_calls:
                tool_result = self.toolkit.execute(tc.name, self.context, tc.arguments)
                tool_calls_used.append({
                    "name": tc.name,
                    "arguments": tc.arguments,
                    "result": tool_result,
                })

                if tc.name == self.reply_tool_name:
                    final_reply = tool_result.get("reply", "")
                    should_stop = True  # 回复工具后本轮结束

                collected = self.toolkit.collect(tc.name, tool_result)
                if collected:
                    state_payload = collected.pop("_state", None)
                    if state_payload:
                        collected_state.update(state_payload)
                    if collected:
                        collected_tool.update(collected)

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(tool_result, ensure_ascii=False),
                })

            if should_stop:
                break  # 已得到最终回复，终止循环

        else:
            if not final_reply:
                final_reply = "（思考中...）"

        return {
            "reply": final_reply,
            "state": collected_state,
            "tool_results": collected_tool,
            "tool_calls_used": tool_calls_used,
            "usage": {"total_tokens": total_tokens},
            "status": bool(collected_state),
            "messages": messages,
        }

    def _detect_intent(self, messages: List[dict], detectors: List[IntentDetector]) -> Optional[str]:
        if not detectors:
            return None
        user_text = self.last_user_text(messages)
        for detector in detectors:
            forced = detector([{"role": "user", "content": user_text}])
            if forced:
                return forced
        return None
