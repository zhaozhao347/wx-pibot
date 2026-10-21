from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, JSON, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base

#会话
class Wechat(Base):
    __tablename__ = "Wechat"
    id:Mapped[int] = mapped_column(primary_key=True,index=True)
    # 会话 wxid（好友 wxid 或群的 xxx@chatroom），唯一且稳定
    wxid: Mapped[str] = mapped_column(Text, nullable=False, unique=True)


#消息
class WXMessage(Base):
    __tablename__ = "WXMessage"
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # 会话 wxid（好友的 wxid 或群的 xxx@chatroom）；昵称会变，wxid 不会
    wxid: Mapped[str] = mapped_column(index=True)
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


# 滚动摘要（长期记忆的压缩替身）
class Summary(Base):
    __tablename__ = "Summary"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # 会话 wxid（好友 wxid 或群的 xxx@chatroom）
    wxid: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    # 摘要文本
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 水位线：摘要已覆盖到的最新 WXMessage.id（<= 此 id 的旧消息已被压进 summary）
    watermark_id: Mapped[int] = mapped_column(nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )