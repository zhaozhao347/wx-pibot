"""监听管理：写 .env + 运行时动态注册。"""

from __future__ import annotations

from flask import Blueprint, request

from src.api import runtime, services, store
from src.api.responses import fail, ok

bp = Blueprint("listen", __name__, url_prefix="/api/listen")


@bp.get("")
def get_listen():
    bot = runtime.get_bot()
    return ok({
        "configured": store.get_listen(),
        "bot_running": bot is not None,
        "entries": [
            {"name": name, "wxid": services.resolve_wxid(name)}
            for name in store.get_listen()
        ],
    })


@bp.post("")
def add_listen():
    body = request.get_json(silent=True) or {}
    name = str(body.get("nickname") or "").strip()
    if not name:
        return fail("昵称不能为空")

    names = store.get_listen()
    if name in names:
        return fail(f"{name} 已在监听列表中")
    names.append(name)
    store.set_listen(names)

    detail = ""
    bot = runtime.get_bot()
    if bot is not None:
        try:
            result = bot.client.AddListenChat(nickname=name, callback=bot.on_msg)
            detail = str(result)
        except Exception as exc:
            detail = f"运行时注册失败：{exc}"

    return ok({"configured": store.get_listen(), "detail": detail}, message=f"已添加 {name}")


@bp.delete("")
def remove_listen():
    name = str(request.args.get("name") or "").strip()
    if not name:
        return fail("缺少 name 参数")

    names = [x for x in store.get_listen() if x != name]
    store.set_listen(names)

    detail = ""
    bot = runtime.get_bot()
    if bot is not None:
        try:
            bot.client.RemoveListenChat(nickname=name, remove=True)
            detail = "已移除运行时监听"
        except TypeError:
            try:
                bot.client.RemoveListenChat(nickname=name)
                detail = "已移除运行时监听"
            except Exception as exc:
                detail = f"运行时移除失败：{exc}"
        except Exception as exc:
            detail = f"运行时移除失败：{exc}"

    return ok({"configured": names, "detail": detail}, message=f"已移除 {name}")
