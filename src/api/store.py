"""配置读写：只操作 .env，不引入新的配置文件。

- LICTEN_USER_LIST：监听的会话显示名
- WECHATAUTO_RHYTHM：拟人节流档位（wechatauto 自己会读）

保留原有排版与注释，只替换目标行的值。
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"

_LINE = re.compile(r"^(?P<lead>\s*)(?P<key>[A-Za-z_][A-Za-z0-9_]*)(?P<sep>\s*=\s*)(?P<value>.*)$")


def _read_lines() -> list[str]:
    if not ENV_PATH.exists():
        return []
    return ENV_PATH.read_text(encoding="utf-8").splitlines()


def _parse_value(raw: str) -> Any:
    raw = raw.strip()
    if not raw:
        return ""
    try:
        return ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        pass
    return raw.strip('"').strip("'")


def read_env() -> dict[str, Any]:
    data: dict[str, Any] = {}
    for line in _read_lines():
        m = _LINE.match(line)
        if m:
            data[m.group("key")] = _parse_value(m.group("value"))
    return data


def _format(value: Any) -> str:
    if isinstance(value, str):
        return f'"{value}"'
    return repr(value)


def write_env(updates: dict[str, Any]) -> None:
    """就地替换若干键；不存在的键追加到文件末尾。"""
    lines = _read_lines()
    seen: set[str] = set()

    for i, line in enumerate(lines):
        m = _LINE.match(line)
        if not m or m.group("key") not in updates:
            continue
        key = m.group("key")
        lines[i] = f"{m.group('lead')}{key}{m.group('sep')}{_format(updates[key])}"
        seen.add(key)

    for key, value in updates.items():
        if key not in seen:
            lines.append(f"{key} = {_format(value)}")

    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ── 监听列表 ──────────────────────────────────────────────
def get_listen() -> list[str]:
    raw = read_env().get("LICTEN_USER_LIST", "")
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw]
    if not raw:
        return []
    return [x.strip() for x in str(raw).split(",") if x.strip()]


def set_listen(names: list[str]) -> list[str]:
    cleaned: list[str] = []
    for name in names:
        name = str(name).strip()
        if name and name not in cleaned:
            cleaned.append(name)
    write_env({"LICTEN_USER_LIST": cleaned})
    return cleaned


# ── 节流档位 ──────────────────────────────────────────────
def get_rhythm_setting() -> str:
    return str(read_env().get("WECHATAUTO_RHYTHM") or "natural")


def set_rhythm_setting(profile: str) -> str:
    write_env({"WECHATAUTO_RHYTHM": profile})
    return profile
