"""拟人节流档位。"""

from __future__ import annotations

from flask import Blueprint, request

from src.api import store
from src.api.responses import fail, ok

bp = Blueprint("rhythm", __name__, url_prefix="/api/rhythm")

VALID = {"off", "fast", "natural", "calm"}


def _rhythm():
    from wechatauto import rhythm

    return rhythm


@bp.get("")
def get_rhythm():
    rhythm = _rhythm()
    current = rhythm.profile()
    return ok({
        "profile": current.name,
        "profiles": {
            name: {
                "gap": list(p.gap),
                "burst": p.burst,
                "window": p.window,
                "cooloff": list(p.cooloff),
                "type_gap": list(p.type_gap),
                "nap": list(p.nap),
            }
            for name, p in rhythm.PROFILES.items()
        },
        "snapshot": rhythm.snapshot(),
        "setting": store.get_rhythm_setting(),
    })


@bp.put("")
def put_rhythm():
    body = request.get_json(silent=True) or {}
    profile = str(body.get("profile") or "").strip()
    if profile not in VALID:
        return fail(f"未知档位：{profile or '(空)'}")

    rhythm = _rhythm()
    rhythm.set_profile(profile)
    store.set_rhythm_setting(profile)

    overrides = {}
    if body.get("gap_min") is not None or body.get("gap_max") is not None:
        lo = float(body.get("gap_min") or 0)
        hi = float(body.get("gap_max") if body.get("gap_max") is not None else lo)
        if hi < lo:
            return fail("gap_max 不能小于 gap_min")
        overrides["gap"] = (lo, hi)
    if body.get("burst") is not None:
        overrides["burst"] = int(body["burst"])
    if overrides:
        rhythm.configure(**overrides)

    current = rhythm.profile()
    return ok({
        "profile": current.name,
        "gap": list(current.gap),
        "burst": current.burst,
    }, message=f"当前档位：{current.name}")
