"""路由蓝图注册。"""

from src.api.routes import listen, messages, prompts, rhythm, status

__all__ = ["BLUEPRINTS"]

BLUEPRINTS = (
    status.bp,
    prompts.bp,
    listen.bp,
    rhythm.bp,
    messages.bp,
)
