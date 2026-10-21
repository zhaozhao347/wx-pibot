"""运行时状态：当前进程里的 WX 实例。

WEB_ONLY 模式下为 None，相关接口返回 available=false。
"""

from __future__ import annotations

import threading
import time
from typing import Any, Optional

_lock = threading.Lock()
_bot: Optional[Any] = None
_error: Optional[str] = None
_started_at = time.time()


def set_bot(bot: Any) -> None:
    global _bot
    with _lock:
        _bot = bot


def get_bot() -> Optional[Any]:
    with _lock:
        return _bot


def set_error(message: str) -> None:
    global _error
    with _lock:
        _error = message


def get_error() -> Optional[str]:
    with _lock:
        return _error


def uptime() -> float:
    return round(time.time() - _started_at, 1)
