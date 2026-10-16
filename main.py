from wxauto import WeChat , Chat , msgs
from loguru import logger
from config import Config

from db.session import engine
from db.base import Base

#建表
Base.metadata.create_all(bind=engine)





#初始化一个微信实例
try:
    wx = WeChat(
        ads=False
        )
except OSError as e:
    logger.error("123")
#监听信息回调函数
def on_msg(Message,chat):
    wx.SendMsg("吼吼")

try:
    for name in Config.LICTEN_USER:
        logger.info(f"{name}")
        #监听
        wx.AddListenChat(nickname=f"{name}", callback=on_msg)
except OSError as e:
    logger.error("123")

#守护线程
wx.KeepRunning()




