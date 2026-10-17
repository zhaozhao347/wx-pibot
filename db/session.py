from sqlalchemy.orm import session , sessionmaker
from sqlalchemy import create_engine
from typing import Generator
import os

#同步
DB_URL = os.getenv("DB_URL")

if DB_URL:
    engine = create_engine(
        DB_URL,
        connect_args = {"check_same_thread": False},
        pool_pre_ping = True,
        pool_size = 10
    )
    db = sessionmaker(
        bind = engine,
        expire_on_commit = False,
        autoflush = False
    )
else:
    raise OSError

def get_db(db):
    try:
        yield
    finally:
        db.close()