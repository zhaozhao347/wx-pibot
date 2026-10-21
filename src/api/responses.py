"""统一响应格式。

所有接口返回：
    {"ok": bool, "message": str, "data": any}

HTTP 状态码保持语义（400/404/503…），前端只需读 ok/message。
"""

from __future__ import annotations

from typing import Any

from flask import jsonify


def ok(data: Any = None, message: str = ""):
    return jsonify({"ok": True, "message": message, "data": data})


def fail(message: str, status: int = 400, data: Any = None):
    body = jsonify({"ok": False, "message": message, "data": data})
    return body, status
