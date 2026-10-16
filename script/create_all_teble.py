from db.base import Base
from db.session import engine
# from models import table

#开发环境下创建所有数据库
Base.metadata.create_all(bind=engine)