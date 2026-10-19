import time 
import functools
from loguru import logger


def timer(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        logger.info(f"函数执行耗时：{end_time - start_time}s")
        return result          
    return wrapper             