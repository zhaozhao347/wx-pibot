"""Flask 应用工厂。"""

from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify, send_from_directory

from src.api.routes import BLUEPRINTS

ROOT = Path(__file__).resolve().parents[2]
WEB_DIST = ROOT / "web" / "dist"


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)

    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)

    # 开发时前端跑在 5173；生产同源，无需 CORS
    @app.after_request
    def cors(response):
        origin = "http://localhost:5173"
        if origin in (__import__("flask").request.headers.get("Origin") or ""):
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
            response.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS"
        return response

    @app.route("/api/<path:_any>", methods=["OPTIONS"])
    def preflight(_any):
        return jsonify({"ok": True})

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"ok": False, "message": "接口不存在", "data": None}), 404

    @app.errorhandler(Exception)
    def server_error(exc):
        app.logger.exception("接口异常")
        return jsonify({"ok": False, "message": str(exc), "data": None}), 500

    if WEB_DIST.exists():
        @app.get("/")
        @app.get("/<path:path>")
        def spa(path: str = ""):
            target = WEB_DIST / path
            if path and target.is_file():
                return send_from_directory(WEB_DIST, path)
            return send_from_directory(WEB_DIST, "index.html")

    return app
