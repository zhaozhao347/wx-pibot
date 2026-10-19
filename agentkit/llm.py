"""通用 LLM 客户端：单次调用 + 消息协议。

可插拔：
- 子类化 LLMClient 实现 _raw_call_impl
- 或传 raw_call callable
- 或用 from_openai 接入 OpenAI 兼容后端
"""

from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional

from agentkit.core.config import settings
from agentkit.core.exceptions import LLMNotConfiguredError


class ToolCall:
    """一次标准化的工具调用"""

    __slots__ = ("id", "name", "arguments")

    def __init__(self, id: str, name: str, arguments: Dict[str, Any]) -> None:
        self.id = id
        self.name = name
        self.arguments = arguments

    def to_api_dict(self) -> dict:
        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.arguments, ensure_ascii=False),
            },
        }

    def __repr__(self) -> str:  # pragma: no cover
        return f"ToolCall(name={self.name!r}, args={self.arguments!r})"


def parse_tool_calls(raw_tool_calls: Any) -> List[ToolCall]:
    """把 LLM 返回的 tool_calls 解析成 ToolCall 列表。

    兼容三种形状：
    - OpenAI 原生: [{"id","type","function":{"name","arguments": json-str}}]
    - 精简 dict:   [{"id","name","arguments": dict|json-str}]
    - 对象:        有 .id/.name/.arguments 属性
    """
    result: List[ToolCall] = []
    for tc in raw_tool_calls or []:
        if hasattr(tc, "name") and hasattr(tc, "arguments"):
            result.append(ToolCall(
                id=getattr(tc, "id", ""), name=tc.name, arguments=tc.arguments,
            ))
            continue
        if not isinstance(tc, dict):
            continue
        if "function" in tc and isinstance(tc["function"], dict):
            fn = tc["function"]
            name = fn.get("name", "")
            arguments = fn.get("arguments", {})
        else:
            name = tc.get("name", "")
            arguments = tc.get("arguments", {})
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = {}
        result.append(ToolCall(
            id=tc.get("id", ""),
            name=name,
            arguments=arguments if isinstance(arguments, dict) else {},
        ))
    return result


class LLMClient:
    """底层 LLM 客户端。

    call() 返回标准化 dict:
        {"content": str, "reasoning": str,
         "tool_calls": [ToolCall, ...], "usage": {"total_tokens": int} | None}
    """

    def __init__(
        self,
        raw_call: Optional[Callable[[List[dict], Optional[str], Optional[list]], dict]] = None,
    ) -> None:
        self._raw_call = raw_call

    def call(
        self,
        messages: List[dict],
        force_tool: Optional[str] = None,
        tools: Optional[List[dict]] = None,
    ) -> dict:
        if self._raw_call is not None:
            raw = self._raw_call(messages, force_tool, tools)
        else:
            raw = self._raw_call_impl(messages, force_tool=force_tool, tools=tools)
        return self._normalize(raw)

    def _raw_call_impl(
        self,
        messages: List[dict],
        force_tool: Optional[str] = None,
        tools: Optional[List[dict]] = None,
    ) -> dict:
        raise NotImplementedError(
            "请子类化 LLMClient 实现 _raw_call_impl，或用 LLMClient.from_openai / raw_call"
        )

    @staticmethod
    def _normalize(raw: dict) -> dict:
        tool_calls = parse_tool_calls(raw.get("tool_calls") or [])
        usage = raw.get("usage")
        return {
            "content": raw.get("content") or "",
            "reasoning": raw.get("reasoning") or "",
            "tool_calls": tool_calls,
            "usage": {
                "total_tokens": usage.get("total_tokens", 0),
            } if isinstance(usage, dict) else None,
        }

    @classmethod
    def from_openai(
        cls,
        client: Any,
        model: str,
        tools: Optional[List[dict]] = None,
        extra_body: Optional[dict] = None,
        response_format: Optional[dict] = None,
    ) -> "LLMClient":
        """用 openai 客户端构造。

        response_format: 可选，透传给 OpenAI 兼容接口的 JSON mode，
        例如 {"type": "json_object"}。默认 None（不开启）。
        """
        tools = tools or []
        extra_body = extra_body or {}

        def _raw_call(messages: List[dict], force_tool: Optional[str], call_tools: Optional[list]) -> dict:
            kwargs: Dict[str, Any] = {"model": model, "messages": messages}
            # 优先用本次调用传入的 tools（loop 每次会带 toolkit schema）
            active_tools = call_tools or tools
            if active_tools:
                kwargs["tools"] = active_tools
            if extra_body:
                kwargs["extra_body"] = extra_body
            if response_format:
                kwargs["response_format"] = response_format
            if force_tool:
                kwargs["tool_choice"] = {
                    "type": "function",
                    "function": {"name": force_tool},
                }
            response = client.chat.completions.create(**kwargs)
            msg = response.choices[0].message
            usage = response.usage
            tool_calls = [
                {
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                }
                for tc in (msg.tool_calls or [])
            ]
            return {
                "content": msg.content or "",
                "reasoning": getattr(msg, "reasoning_content", None) or "",
                "tool_calls": tool_calls,
                "usage": {
                    "total_tokens": usage.total_tokens,
                } if usage else None,
            }

        return cls(raw_call=_raw_call)

    @classmethod
    def default(
        cls,
        tools: Optional[List[dict]] = None,
        response_format: Optional[dict] = None,
    ) -> "LLMClient":
        """用配置（llm_api_key / llm_base_url / llm_model）构造默认客户端。

        response_format: 可选，开启 JSON mode（默认不开启）。
        """
        if not settings.llm_api_key:
            raise LLMNotConfiguredError("llm_api_key 未配置（检查 .env 的 DEEP_SEEK_KEYS / LLM_API_KEY）")
        from openai import OpenAI
        client = OpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
        )
        return cls.from_openai(
            client=client,
            model=settings.llm_model,
            tools=tools,
            extra_body={"thinking": {"type": "disabled"}},
            response_format=response_format,
        )
