import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DB_URL = os.getenv("DB_URL")

if not DB_URL:
    raise RuntimeError(
        "DB_URL is not set. Define it in the project .env file or the process environment."
    )

engine = create_engine(
    DB_URL,
    connect_args={"check_same_thread": False},
    pool_pre_ping=True,
    pool_size=10,
)
SessionLocal = sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=False,
)

def get_db(db):
    """记得close"""
    db = SessionLocal()
    try:
        yield
    finally:
        db.close()