import ast
import os
import time
import threading
from pathlib import Path

from dotenv import load_dotenv

from agentkit.reply import ReplyAgent
from wechatauto import WeChat , WeChatDB
from wechatauto.msgs.mattr import SystemMessage
from loguru import logger

from db.db import WXMessage
from db.session import SessionLocal

from src.context import ContextManager

# 最后一条消息之后安静这么久才回复
DEBOUNCE_SECONDS = 6.0
# 多条回复之间的间隔
SEND_INTERVAL = 1.0

# 加载项目根目录的 .env
load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def _parse_list(raw: str) -> list[str]:
    raw = (raw or "").strip()
    if not raw:
        return []
    try:
        value = ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        value = [x.strip() for x in raw.split(",") if x.strip()]
    return value if isinstance(value, list) else [value]


LICTEN_USER_LIST = _parse_list(os.getenv("LICTEN_USER_LIST", ""))






#微信类
class WX():
    def __init__(self):
        self.client = WeChat()
        self.ask = Ask()
        # 每个会话一个待触发的计时器：{wxid: threading.Timer}
        self._timers: dict[str, threading.Timer] = {}
        self._timer_lock = threading.Lock()

    def on_msg(self, message, chat):
        """收到消息：先落库，再重置该会话的 7 秒计时器，然后立刻返回。"""
        logger.info("回调函数触发")

        # 系统消息不处理
        if isinstance(message, SystemMessage):
            return
        # 只处理对方发来的消息
        if getattr(message, "attr", "") != "friend":
            return

        # 会话 wxid：群聊是 xxx@chatroom，私聊是对方 wxid。
        # 昵称/备注会变，wxid 不会，所以用它做会话键。
        wxid = getattr(chat, "_wxid", "") or chat.who or getattr(message, "sender", "") or "未知"

        # 1) 用户消息落库
        db = SessionLocal()
        try:
            db.add(WXMessage(
                wxid=wxid,
                message=[{
                    "role": "user",
                    "type": getattr(message, "type", ""),
                    "content": getattr(message, "content", ""),
                }],
            ))
            db.commit()
        finally:
            db.close()
        logger.info("用户消息落库")

        # 2) 取消上一次的计时，重新开始倒计时
        with self._timer_lock:
            old = self._timers.get(wxid)
            if old is not None:
                old.cancel()
            timer = threading.Timer(DEBOUNCE_SECONDS, self._reply, args=(wxid, chat))
            timer.daemon = True
            self._timers[wxid] = timer
            timer.start()

    def _reply(self, wxid, chat):
        """7 秒内没有新消息时由计时器线程调用：调 LLM、落库、发送。

        前面几条消息已经落库，build_context 会一起读出来，所以这里
        不需要在内存里合并。
        """
        with self._timer_lock:
            self._timers.pop(wxid, None)

        # 滚动摘要：活跃消息攒够了就先压旧，再拼上下文
        self.ask.ctx.summarize_older(wxid)
        # 历史里最后一条就是刚存的那条用户消息，取出来当本轮输入
        history = self.ask.ctx.load(wxid)
        if not history:
            return
        last = history.pop()
        text = (last.get("content") or "").strip()
        if last.get("role") != "user" or not text:
            return

        logger.info(f"[{wxid}] send to llm：{text}")
        reply = self.ask.send(text=text, chat=chat, history=history)
        if not reply:
            return

        db = SessionLocal()
        try:
            db.add(WXMessage(
                wxid=wxid,
                message=[{
                    "role": "assistant",
                    "type": "text",
                    "content": "\n".join(reply),
                }],
            ))
            db.commit()
        finally:
            db.close()
        logger.info("llm消息落库")

        for one_msg in reply:
            logger.info(f"发送：{one_msg}")
            chat.SendMsg(one_msg)
            time.sleep(SEND_INTERVAL)

    def start(self):
        """开始监听，此方法由main.py管理"""
        for name in LICTEN_USER_LIST:
            logger.info(f"开始监听：{name}")
            # 开始监听
            self.client.AddListenChat(nickname=name, callback=self.on_msg)
            time.sleep(2)
        self.client.KeepRunning()


        
        


#llmclient
class Ask:
    def __init__(self):
        # 复杂度（schema / 强制工具调用 / 结果归一化）都在 agentkit.reply 里
        self.ask_client = ReplyAgent()
        # 上下文/记忆逻辑独立在 ContextManager，Ask 只做业务胶水
        self.ctx = ContextManager()

    def send(self, text: str, chat, history: list[dict] | None = None) -> list[str]:
        """拼接上下文（新消息 + 对话历史）并发送给 llm。

        text:    本轮用户输入
        chat:    监听回调的 Chat 对象，chat._wxid 即会话 wxid
        history: 可选，直接指定历史；不传则从 ContextManager 查
        """
        wxid = getattr(chat, "_wxid", "") or chat.who
        return self.ask_client.reply(
            text=text,
            system_prompt=self.ctx.get_system_prompt(wxid),
            messages=history if history is not None else self.ctx.load(wxid),
        )
