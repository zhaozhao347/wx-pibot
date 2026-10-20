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

from db.db import Wechat, WXMessage, WXPrompt
from db.session import get_db , SessionLocal
from sqlalchemy import select

# 最后一条消息之后安静这么久才回复
DEBOUNCE_SECONDS = 7.0
# 多条回复之间的间隔
SEND_INTERVAL = 1.5


 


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


def _get_prompt(name: str) -> str | None:
    """从数据库中取提示词"""
    session = SessionLocal()
    try:
        return session.scalars(
            select(WXPrompt.prompt)
            .join(Wechat, WXPrompt.Wechat_id == Wechat.id)
            .where(Wechat.name == name)
        ).first()
    finally:
        session.close()


def get_system_prompt(user_name: str) -> str:
    """按会话显示名查 WXPrompt 表拿人设；查不到返回空串"""
    return (_get_prompt(user_name) or "").strip()






#微信类
class WX():
    def __init__(self):
        self.client = WeChat()
        self.ask = Ask()
        # 每个会话一个待触发的计时器：{会话名: threading.Timer}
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

        user_name = chat.who or getattr(message, "sender", "") or "未知"

        # 1) 用户消息落库（时间约几毫秒，不阻塞通道）
        db = SessionLocal()
        try:
            db.add(WXMessage(
                user_name=user_name,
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

        # 2) 取消上一次的计时，重新开始 7 秒倒计时
        with self._timer_lock:
            old = self._timers.get(user_name)
            if old is not None:
                old.cancel()
            timer = threading.Timer(DEBOUNCE_SECONDS, self._reply, args=(user_name, chat))
            timer.daemon = True
            self._timers[user_name] = timer
            timer.start()

    def _reply(self, user_name, chat):
        """7 秒内没有新消息时由计时器线程调用：调 LLM、落库、发送。

        前面几条消息已经落库，build_context 会一起读出来，所以这里
        不需要在内存里合并。
        """
        with self._timer_lock:
            self._timers.pop(user_name, None)

        # 历史里最后一条就是刚存的那条用户消息，取出来当本轮输入
        history = self.ask.build_context(user_name)
        if not history:
            return
        last = history.pop()
        text = (last.get("content") or "").strip()
        if last.get("role") != "user" or not text:
            return

        logger.info(f"[{user_name}] send to llm：{text}")
        reply = self.ask.send(text=text, chat=chat, history=history)
        if not reply:
            return

        db = SessionLocal()
        try:
            db.add(WXMessage(
                user_name=user_name,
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
            time.sleep(5)
        self.client.KeepRunning()


        
        


#llmclient
class Ask:
    def __init__(self):
        # 复杂度（schema / 强制工具调用 / 结果归一化）都在 agentkit.reply 里
        self.ask_client = ReplyAgent()

    def send(self, text: str, chat, history: list[dict] | None = None) -> list[str]:
        """拼接上下文（新消息 + 对话历史）并发送给 llm。

        text:    本轮用户输入
        chat:    监听回调的 Chat 对象，chat.who 即会话名
        history: 可选，直接指定历史；不传则从数据库查
        """
        chat_name = chat.who          # 属性，不是方法
        return self.ask_client.reply(
            text=text,
            system_prompt=get_system_prompt(chat_name),
            messages=history if history is not None else self.build_context(chat_name),
        )
    def build_context(self, name: str, limit: int = 100) -> list[dict]:
        """查某会话最新 limit 条消息，拼成 LLM messages 列表 [{role, content}]。"""
        session = SessionLocal()
        try:
            rows = session.scalars(
                select(WXMessage)
                .where(WXMessage.user_name == name)
                .order_by(WXMessage.created_at.desc(), WXMessage.id.desc())
                .limit(limit)
            ).all()
        finally:
            session.close()

        # created_at 降序（最新在前）→ 反转为时间正序（最旧在前），符合对话习惯
        rows = list(reversed(rows))

        messages = []
        for row in rows:
            for item in (row.message or []):
                # 存的消息 dict 里优先取 role；没有则按 type 推断
                role = item.get("role") or ("assistant" if item.get("type") == "self" else "user")
                messages.append({"role": role, "content": item.get("content", "")})
        history = messages
        return history
        
    
