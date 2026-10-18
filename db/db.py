from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, JSON, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class ChatHistory(Base):
    """每个微信会话的 LLM 对话历史（多轮上下文）。"""

    __tablename__ = "chat_history"

    session: Mapped[str] = mapped_column(Text, primary_key=True)  # 会话标识（监听昵称）
    history: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
    )