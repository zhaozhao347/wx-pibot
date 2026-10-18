import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# 加载项目根目录的 .env
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DB_URL = os.getenv("DB_URL", "sqlite:///./db/my_database.db")

# 确保 sqlite 文件所在目录存在（相对路径相对当前工作目录）
if DB_URL.startswith("sqlite:///") and ":memory:" not in DB_URL:
    db_path = DB_URL[len("sqlite:///"):]
    parent = Path(db_path).parent
    if str(parent) not in ("", "."):
        parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DB_URL,
    connect_args={"check_same_thread": False},
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=False,
)


def init_db() -> None:
    """建表（create_all，幂等）。"""
    from db.base import Base
    import db.db  # noqa: F401  确保模型已注册

    Base.metadata.create_all(bind=engine)