"""agentkit 冒烟测试：不调真实 LLM，验证完整链路（无状态）。

覆盖：首轮对话（agent 循环 + 工具）→ 返回完整历史 → 二次对话带历史。

用法:
    cd 项目根目录
    python -m agentkit.scripts.smoke_test
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from agentkit import Agent
from agentkit.llm import LLMClient
from agentkit.registry import ToolKit


# ── 假 LLM：脚本驱动，模拟 OpenAI 返回 ──
class FakeLLM(LLMClient):
    """脚本：("tool", name, args) → 返回工具调用;("reply", text) → 直接回复"""

    def __init__(self, script):
        super().__init__()
        self.script = list(script)
        self.call_count = 0

    def _raw_call_impl(self, messages, force_tool=None, tools=None):
        if force_tool:
            action = ("tool", force_tool, {})
        else:
            action = self.script[self.call_count % len(self.script)]
        self.call_count += 1
        if action[0] == "tool":
            name, args = action[1], action[2]
            return {
                "content": "",
                "reasoning": "",
                "tool_calls": [{"id": f"c{self.call_count}", "name": name, "arguments": args}],
                "usage": {"total_tokens": 10},
            }
        return {
            "content": action[1],
            "reasoning": "",
            "tool_calls": [],
            "usage": {"total_tokens": 10},
        }


def build_tools() -> ToolKit:
    kit = ToolKit()

    @kit.tool(
        schema={"type": "function", "function": {"name": "echo", "parameters": {"type": "object", "properties": {"msg": {"type": "string"}}}}},
        collect=lambda r: {"echo": r.get("msg")} if r.get("ok") else None,
    )
    def handle_echo(ctx, args):
        return {"ok": True, "msg": args.get("msg", "")}

    @kit.tool(
        schema={"type": "function", "function": {"name": "reply", "parameters": {"type": "object", "properties": {"text": {"type": "string"}}}}},
        collect=lambda r: None,
    )
    def handle_reply(ctx, args):
        return {"handled": True, "reply": args.get("text", "")}

    return kit


def run_smoke() -> None:
    kit = build_tools()
    fake = FakeLLM([
        ("tool", "echo", {"msg": "你好呀"}),
        ("reply", "收到你的话了"),
    ])

    agent = Agent(toolkit=kit, reply_tool_name="reply").set_llm(fake)

    # 1. 首轮对话（echo 工具 + reply）
    result = agent.chat("测试一下", system_prompt="你是测试助手")
    print("\n回复:", result["reply"])
    print("工具结果:", result["tool_results"])
    print("工具调用:", result["tool_calls_used"])
    assert result["reply"] == "收到你的话了"
    assert result["tool_results"].get("echo") == "你好呀"
    assert len(result["tool_calls_used"]) == 1  # 只有 echo(reply 是最终回复不记录)

    # 2. 历史消息（含 system + user + assistant/tool 过程）
    history = result["messages"]
    print(f"\n历史消息 {len(history)} 条:")
    for m in history:
        role = m.get("role")
        content = str(m.get("content", ""))[:40]
        print(f"  [{role}] {content}")
    assert history[0]["role"] == "system"
    assert history[1]["role"] == "user"
    assert any(m.get("role") == "tool" for m in history)

    # 3. 二次对话带历史
    fake2 = FakeLLM([("reply", "第二轮回复")])
    agent2 = Agent(toolkit=kit, reply_tool_name="reply").set_llm(fake2)
    result2 = agent2.chat("再来一句", messages=history)
    print("\n第二轮回复:", result2["reply"])
    assert result2["reply"] == "第二轮回复"
    assert len(result2["messages"]) > len(history)

    print("\n冒烟测试全部通过！")


if __name__ == "__main__":
    run_smoke()