from src.ask_to_LLM import WX
from loguru import logger

if __name__ == "__main__":
    bot = WX()
    bot.start()
    logger.info("启动成功")
