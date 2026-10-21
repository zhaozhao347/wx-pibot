"""状态总览。"""

from __future__ import annotations

from flask import Blueprint

from src.api import runtime, services, store
from src.api.responses import ok

bp = Blueprint("status", __name__, url_prefix="/api")


def _rhythm_snapshot() -> dict:
    try:
        from wechatauto import rhythm

        snap = rhythm.snapshot()
        snap["available"] = True
        return snap
    except Exception as exc:
        return {"available": False, "error": str(exc)}


@bp.get("/status")
def status():
    bot = runtime.get_bot()
    return ok({
        "bot_running": bot is not None,
        "bot_error": runtime.get_error(),
        "uptime": runtime.uptime(),
        "wechat_available": services.wechat_available(),
        "listen": store.get_listen(),
        "rhythm_setting": store.get_rhythm_setting(),
        "rhythm": _rhythm_snapshot(),
        "sessions": services.list_sessions(),
    })


@bp.get("/health")
def health():
    return ok({"alive": True})
