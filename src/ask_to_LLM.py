import ast
import os
import time
from pathlib import Path

from dotenv import load_dotenv

from agentkit.runner import Agent
from wechatauto import WeChat , WeChatDB
from loguru import logger

from db.db import WXMessage
from db.session import get_db , SessionLocal
from sqlalchemy import select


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
SYSTEM_PROMPT = os.getenv("SYSTEM_PROMPT", "你是一个乐于助人的助手")

#微信类
class WX():
    def __init__(self):
        self.client = WeChat()
        self.ask = Ask()
    def on_msg(self, message, chat):
        logger.info("回调函数触发")
        if getattr(message, "attr", "") == "friend":
            #拿到最后一个消息对象，然后解析
            #自己实例化session，然后搓orm，最后commit，手动close
            user_name = getattr(message, "sender", "") or "未知"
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
            #微信发送
            reply = self.ask.send(message=message)
            #llm对话落库
            db = SessionLocal()
            llm_result_orm = WXMessage(
                user_name=user_name,
                message=[{
                    "role": "assistant",
                    "type": "text",
                    "content": reply,
                }],
            )
            db.add(llm_result_orm)
            db.commit()
            db.close()

            chat.SendMsg(reply)

    def start(self):
        for name in LICTEN_USER_LIST:
            logger.info(name)
            # 开始监听
            self.client.AddListenChat(nickname=name, callback=self.on_msg)
            time.sleep(5)
        self.client.KeepRunning()


#llmclient
class Ask:
    def __init__(self, history: list | None = None):
        self.ask_client = Agent()
        self.history = history or []
    def send(self, message):
        result = self.ask_client.chat(
            text=message.content,
            system_prompt=SYSTEM_PROMPT,
            messages=self.history
        )
        return result["reply"]
    def build_context(self, limit: int = 100) -> list[dict]:
        """从数据库查最新 limit 条消息，拼成 LLM messages 列表 [{role, content}]。"""
        session = SessionLocal()
        try:
            rows = session.scalars(
                select(WXMessage).order_by(WXMessage.created_at.desc()).limit(limit)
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
        return messages
        
    
