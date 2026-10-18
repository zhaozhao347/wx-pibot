from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, JSON, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base

#会话
class Wechat(Base):
    __tablename__ = "Wechat"
    id:Mapped[int] = mapped_column(primary_key=True,index=True)
    name: Mapped[str] = mapped_column(Text,nullable=False)


#消息
class WXMessage(Base):
    __tablename__ = "WXMessage"
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_name: Mapped[str] = mapped_column(index=True)
    message: Mapped[list[dict[str, Any]]] = mapped_column(
        #消息可存：json，文本，链接
        JSON,
        nullable=False,
        default=list,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


# 会话 prompt（与消息同级，归属于会话）
class WXPrompt(Base):
    __tablename__ = "WXPrompt"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    Wechat_id: Mapped[int] = mapped_column(ForeignKey("Wechat.id", ondelete="CASCADE"), index=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )