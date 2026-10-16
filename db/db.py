from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from base import Base

class Wechat(Base):
    __tablename__ = "Wechat"
    id:Mapped[int] = mapped_column(primary_key=True,index=True)
    name = [str] = mapped_column()



class WXMessage(Base):
    __tablename__ = "WXMessage"
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    Wechat_id[int] = 
    user_name: Mapped[str] = mapped_column(primary_key=True, index=True)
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