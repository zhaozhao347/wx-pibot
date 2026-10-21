"""全局配置读取（供 start.py 等启动逻辑复用）。

复用 src.api.store 的 .env 读写，避免重复实现；此处只做启动层需要的
轻量封装与合法性校验。
"""

from __future__ import annotations

from src.api.store import get_rhythm_setting

# 与 src/api/routes/rhythm.py 的 VALID 保持一致
_RHYTHM_VALID = {"off", "fast", "natural", "calm"}


def rhythm_profile() -> str:
    """返回当前拟人节流档位；非法值回退到 natural。"""
    profile = (get_rhythm_setting() or "natural").strip().lower()
    return profile if profile in _RHYTHM_VALID else "natural"
