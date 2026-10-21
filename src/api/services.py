"""数据访问封装：数据库 + wechatauto 只读查询。

只做查询与写入，不含业务判断，供各路由复用。
"""

from __future__ import annotations

import threading
from typing import Any, Optional

from sqlalchemy import func, select

from db.db import Wechat, WXMessage, WXPrompt
from db.session import SessionLocal

_wxdb = None
_wxdb_failed = False
_wxdb_lock = threading.Lock()

DISPLAY_NAME_CACHE: dict[str, str] = {}


# ── 提示词 ────────────────────────────────────────────────
def list_prompts() -> list[dict[str, Any]]:
    session = SessionLocal()
    try:
        rows = session.execute(
            select(Wechat.wxid, WXPrompt.prompt)
            .join(WXPrompt, WXPrompt.Wechat_id == Wechat.id)
            .order_by(Wechat.wxid)
        ).all()
        return [
            {
                "wxid": wxid,
                "name": display_name(wxid),
                "prompt": prompt or "",
                "length": len(prompt or ""),
            }
            for wxid, prompt in rows
        ]
    finally:
        session.close()


def get_prompt(wxid: str) -> Optional[str]:
    session = SessionLocal()
    try:
        return session.scalars(
            select(WXPrompt.prompt)
            .join(Wechat, WXPrompt.Wechat_id == Wechat.id)
            .where(Wechat.wxid == wxid)
        ).first()
    finally:
        session.close()


def set_prompt(wxid: str, prompt: str) -> None:
    session = SessionLocal()
    try:
        wechat = session.scalars(select(Wechat).where(Wechat.wxid == wxid)).first()
        if wechat is None:
            wechat = Wechat(wxid=wxid)
            session.add(wechat)
            session.flush()
        row = session.scalars(
            select(WXPrompt).where(WXPrompt.Wechat_id == wechat.id)
        ).first()
        if row is None:
            session.add(WXPrompt(Wechat_id=wechat.id, prompt=prompt))
        else:
            row.prompt = prompt
        session.commit()
    finally:
        session.close()


def delete_prompt(wxid: str) -> int:
    session = SessionLocal()
    try:
        wechat = session.scalars(select(Wechat).where(Wechat.wxid == wxid)).first()
        if wechat is None:
            return 0
        rows = session.scalars(
            select(WXPrompt).where(WXPrompt.Wechat_id == wechat.id)
        ).all()
        for row in rows:
            session.delete(row)
        session.commit()
        return len(rows)
    finally:
        session.close()


# ── 消息 ──────────────────────────────────────────────────
def list_sessions() -> list[dict[str, Any]]:
    session = SessionLocal()
    try:
        rows = session.execute(
            select(
                WXMessage.wxid,
                func.count(WXMessage.id),
                func.max(WXMessage.created_at),
            ).group_by(WXMessage.wxid)
        ).all()
        return [
            {
                "wxid": wxid,
                "name": display_name(wxid),
                "count": count,
                "last_at": last_at.isoformat(sep=" ") if last_at else None,
            }
            for wxid, count, last_at in rows
        ]
    finally:
        session.close()


def list_messages(wxid: str, limit: int = 100) -> list[dict[str, Any]]:
    session = SessionLocal()
    try:
        rows = session.scalars(
            select(WXMessage)
            .where(WXMessage.wxid == wxid)
            .order_by(WXMessage.created_at.desc(), WXMessage.id.desc())
            .limit(limit)
        ).all()
        out: list[dict[str, Any]] = []
        for row in reversed(list(rows)):
            for item in row.message or []:
                out.append({
                    "id": row.id,
                    "role": item.get("role", ""),
                    "type": item.get("type", ""),
                    "content": item.get("content", ""),
                    "created_at": row.created_at.isoformat(sep=" ") if row.created_at else None,
                })
        return out
    finally:
        session.close()


def clear_messages(wxid: str) -> int:
    session = SessionLocal()
    try:
        rows = session.scalars(
            select(WXMessage).where(WXMessage.wxid == wxid)
        ).all()
        for row in rows:
            session.delete(row)
        session.commit()
        return len(rows)
    finally:
        session.close()


# ── wechatauto 只读查询 ───────────────────────────────────
def _get_wxdb():
    """惰性获取 WeChatDB；微信未运行时返回 None（只尝试一次）。"""
    global _wxdb, _wxdb_failed
    if _wxdb is not None or _wxdb_failed:
        return _wxdb
    with _wxdb_lock:
        if _wxdb is not None or _wxdb_failed:
            return _wxdb
        try:
            from wechatauto import WeChatDB

            _wxdb = WeChatDB()
        except Exception:
            _wxdb_failed = True
    return _wxdb


def display_name(wxid: str) -> str:
    """wxid → 显示名；解析不到就返回 wxid。"""
    if not wxid:
        return ""
    if wxid in DISPLAY_NAME_CACHE:
        return DISPLAY_NAME_CACHE[wxid]
    db = _get_wxdb()
    name = wxid
    if db is not None:
        try:
            if wxid.endswith("@chatroom"):
                name = db.group_id_to_name(wxid) or wxid
            else:
                name = db.get_nickname(wxid) or wxid
        except Exception:
            name = wxid
    DISPLAY_NAME_CACHE[wxid] = name
    return name


def resolve_wxid(name: str) -> Optional[str]:
    """显示名 → wxid；解析不到返回 None。"""
    name = (name or "").strip()
    if not name:
        return None
    if name.endswith("@chatroom") or name.startswith("wxid_"):
        return name
    db = _get_wxdb()
    if db is None:
        return None
    try:
        group = db.group_name_to_id(name)
        if group:
            return group
        for hit in db.search_contact(name):
            if name in (hit.get("nick_name"), hit.get("remark")):
                return hit["username"]
    except Exception:
        return None
    return None


def wechat_available() -> bool:
    return _get_wxdb() is not None
