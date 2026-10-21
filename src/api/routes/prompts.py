"""提示词管理。"""

from __future__ import annotations

from flask import Blueprint, request

from src.api import services
from src.api.responses import fail, ok

bp = Blueprint("prompts", __name__, url_prefix="/api/prompts")


@bp.get("")
def list_prompts():
    return ok(services.list_prompts())


@bp.get("/resolve/<path:name>")
def resolve(name: str):
    wxid = services.resolve_wxid(name)
    if not wxid:
        return fail(f"解析不到 {name}（微信是否在运行？）", 404)
    return ok({"name": name, "wxid": wxid})


@bp.get("/<path:wxid>")
def get_prompt(wxid: str):
    prompt = services.get_prompt(wxid)
    if prompt is None:
        return fail(f"未找到 {wxid} 的提示词", 404)
    return ok({"wxid": wxid, "name": services.display_name(wxid), "prompt": prompt})


@bp.put("/<path:wxid>")
def put_prompt(wxid: str):
    body = request.get_json(silent=True) or {}
    text = str(body.get("prompt") or "").strip()
    if not text:
        return fail("提示词不能为空")
    services.set_prompt(wxid, text)
    return ok({"wxid": wxid, "length": len(text)}, message="已保存")


@bp.delete("/<path:wxid>")
def delete_prompt(wxid: str):
    removed = services.delete_prompt(wxid)
    if not removed:
        return fail(f"{wxid} 没有提示词", 404)
    return ok(message=f"已删除 {removed} 条")
