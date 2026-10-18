import ast
import os
import time
from pathlib import Path

from dotenv import load_dotenv

from agentkit.runner import Agent
from wechatauto import WeChat
from loguru import logger

from db.session import SessionLocal, init_db
from db.db import ChatHistory


# 加载项目根目录的 .env
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

# 建表（幂等）
init_db()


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
MAX_HISTORY_MESSAGES = int(os.getenv("MAX_HISTORY_MESSAGES", "50"))

#微信类
class WX():
    def __init__(self):
        self.client = WeChat()
        self.ask = Ask()
    def on_msg(self, message, chat):
        logger.info("回调函数触发")
        if getattr(message, "attr", "") == "friend":
            reply = self.ask.send(message=message, session=chat.who)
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
    def __init__(self):
        self.ask_client = Agent()

    def _load_history(self, session: str | None) -> list[dict]:
        if not session:
            return []
        with SessionLocal() as s:
            row = s.get(ChatHistory, session)
            return list(row.history) if row else []

    def _save_history(self, session: str | None, history: list[dict]) -> None:
        if not session:
            return
        with SessionLocal() as s:
            row = s.get(ChatHistory, session)
            if row is None:
                row = ChatHistory(session=session, history=[])
                s.add(row)
            row.history = history
            s.commit()

    def send(self, message, session: str | None = None):
        history = self._load_history(session)
        result = self.ask_client.chat(
            text=message.content,
            messages=history,
            system_prompt=SYSTEM_PROMPT,
        )
        # 只持久化 user/assistant/tool，system 每次由 chat 重新注入，避免重复累积
        new_history = [m for m in result["messages"] if m.get("role") != "system"]
        # 截断，防止历史无限增长撑爆上下文
        new_history = new_history[-MAX_HISTORY_MESSAGES:]
        self._save_history(session, new_history)
        return result["reply"]


        