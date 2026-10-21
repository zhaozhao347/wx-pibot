"""启动入口：机器人监听 + Web 管理面板。

用法：
    python start.py                # 机器人 + 面板（默认 http://127.0.0.1:8000）
    python start.py --no-bot       # 只起面板（微信没开时调试前端）
    python start.py --port 9000
"""

import argparse
import threading

import uvicorn
from loguru import logger

from src.api import runtime
from src.api.app import create_app
import src.settings_store as settings


def _start_bot() -> None:
    try:
        from src.ask_to_LLM import WX

        bot = WX()
        runtime.set_bot(bot)
        threading.Thread(target=bot.start, name="wx-bot", daemon=True).start()
        logger.info("机器人监听已启动")
    except Exception as exc:
        runtime.set_error(f"{type(exc).__name__}: {exc}")
        logger.exception(f"机器人启动失败：{exc}")


def _apply_rhythm() -> None:
    try:
        from wechatauto import rhythm

        rhythm.set_profile(settings.rhythm_profile())
    except Exception as exc:
        logger.warning(f"应用节流档位失败：{exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="WeChat Bot + Web 控制台")
    parser.add_argument("--no-bot", action="store_true", help="只启动 Web 面板")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="代码改动自动重载（仅后端）")
    args = parser.parse_args()

    _apply_rhythm()
    if not args.no_bot:
        _start_bot()

    app = create_app()
    logger.info(f"控制台： http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, reload=args.reload, log_level="info")


if __name__ == "__main__":
    main()
