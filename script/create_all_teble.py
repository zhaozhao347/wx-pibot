import sys
from pathlib import Path
from loguru import logger

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from db.session import engine
from db.base import Base
import db.db as db_models  # noqa: F401  确保所有模型已注册

#开发环境下创建所有数据库

Base.metadata.create_all(bind=engine)
logger.info("创建数据库成功")