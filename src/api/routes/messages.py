"""消息查看、清空与手动发送。"""

from __future__ import annotations

from flask import Blueprint, request

from src.api import runtime, services
from src.api.responses import fail, ok

bp = Blueprint("messages", __name__, url_prefix="/api/messages")


@bp.get("")
def list_messages():
    wxid = str(request.args.get("wxid") or "").strip()
    if not wxid:
        return fail("缺少 wxid 参数")
    limit = request.args.get("limit", default=100, type=int)
    limit = max(1, min(limit or 100, 500))
    return ok({
        "wxid": wxid,
        "name": services.display_name(wxid),
        "messages": services.list_messages(wxid, limit),
    })


@bp.delete("")
def clear_messages():
    wxid = str(request.args.get("wxid") or "").strip()
    if not wxid:
        return fail("缺少 wxid 参数")
    removed = services.clear_messages(wxid)
    return ok(message=f"已清空 {removed} 条")


@bp.post("/send")
def send_message():
    bot = runtime.get_bot()
    if bot is None:
        return fail("机器人未运行（用 --no-bot 启动时不能发送）", 503)

    body = request.get_json(silent=True) or {}
    wxid = str(body.get("wxid") or "").strip()
    text = str(body.get("text") or "").strip()
    if not wxid or not text:
        return fail("wxid 与 text 都不能为空")

    try:
        result = bot.client.SendMsg(text, who=wxid)
    except Exception as exc:
        return fail(f"发送失败：{exc}", 500)
    return ok(message=f"已发送：{result}")
