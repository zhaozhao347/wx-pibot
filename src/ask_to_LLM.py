import ast
import os
import time
from pathlib import Path

from dotenv import load_dotenv

from agentkit.reply import ReplyAgent
from wechatauto import WeChat , WeChatDB
from loguru import logger

from db.db import Wechat, WXMessage, WXPrompt
from db.session import get_db , SessionLocal
from sqlalchemy import select

from tool.timer import timer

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
    """按会话显示名查 WXPrompt 表拿人设；查不到返回空串（不设全局兜底）。"""
    return (_get_prompt(user_name) or "").strip()






#微信类
class WX():
    def __init__(self):
        self.client = WeChat()
        self.ask = Ask()

    @timer
    def on_msg(self, message, chat):
        """收到后自动触发回调函数，并完成用户消息落库，send to llm，llm消息落库，发送的逻辑"""
        logger.info("回调函数触发")

        #若为系统消息，直接返回
        if getattr(message,"attr","") == "系统消息":
            return
        #若为好友消息，则回复
        if getattr(message, "attr", "") == "friend":
            #拿到最后一个消息对象，然后解析
            #自己实例化session，然后搓orm，最后commit，手动close
            #用会话名做落库键，与 build_context 的过滤条件保持同一维度
            user_name = chat.who or getattr(message, "sender", "") or "未知"
            #用户消息落库
            db = SessionLocal()
            user_message_orm = WXMessage(
                user_name=user_name,
                message=[{
                    "role": "user",
                    "type": getattr(message, "type", ""),
                    "content": getattr(message, "content", ""),
                }],
            )
            db.add(user_message_orm)
            db.commit()
            db.close()
            logger.info("用户消息落库")
            #发送给llm（send 内部用 chat.who 检索提示词与上下文）
            logger.info(f"send to llm：{message}")
            reply = self.ask.send(message=message, chat=chat)
            #LLM 无有效产出（空列表）时静默：不发送、不落库，避免污染上下文
            if not reply:
                return
            #llm对话落库
            db = SessionLocal()
            llm_result_orm = WXMessage(
                user_name=user_name,
                message=[{
                    "role": "assistant",
                    "type": "text",
                    "content": "\n".join(reply),
                }],
            )
            db.add(llm_result_orm)
            db.commit()
            db.close()
            logger.info("llm消息落库")
            #CHAT
            for one_msg in reply:
                logger.info(f"发送：{one_msg}")
                chat.SendMsg(one_msg)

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

    def send(self, message, chat) -> list[str]:
        """拼接上下文（触发回调函数的新消息+对话历史）并发送给llm"""
        chat_name = chat.who          # 属性，不是方法
        return self.ask_client.reply(
            text=message.content,
            system_prompt=get_system_prompt(chat_name),
            messages=self.build_context(chat_name),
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
        
    
