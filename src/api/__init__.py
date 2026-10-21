"""HTTP 层：Flask 应用与路由。

与业务代码解耦，只做「读数据库 / 调库 / 改配置」，不改动业务模块。
"""

from src.api.app import create_app

__all__ = ["create_app"]
