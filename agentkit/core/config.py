"""配置，所有可调参数统一入口"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> str:
    """从包目录向上找 .env：agentkit/.env → my_fastapi_app/.env → 项目根/.env"""
    start = Path(__file__).resolve().parent.parent
    for d in [start, start.parent, start.parent.parent]:
        p = d / ".env"
        if p.exists():
            return str(p)
    return str(start / ".env")


_ENV_FILE = _find_env_file()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        # 兼容项目 .env 的命名：DEEP_SEEK_KEYS → llm_api_key 等
        populate_by_name=True,
    )

    # ── LLM ──
    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-v4-flash"

    # 兼容别名（.env 里用的是这些名）
    api_key: Optional[str] = None
    deep_seek_keys: Optional[str] = None
    agent_url: Optional[str] = None
    default_model: Optional[str] = None

    # ── 模型上下文窗口 ──
    model_context_windows: dict = {
        "deepseek-v4-flash": 1_000_000,
        "deepseek-v4-pro": 1_000_000,
    }

    def _fill_aliases(self) -> None:
        """把 .env 的旧字段名映射到新字段名"""
        if not self.llm_api_key and self.api_key:
            self.llm_api_key = self.api_key
        if not self.llm_api_key and self.deep_seek_keys:
            self.llm_api_key = self.deep_seek_keys
        if self.agent_url:
            self.llm_base_url = self.agent_url
        if self.default_model:
            self.llm_model = self.default_model


if os.getenv("DEEP_SEEK_KEYS"):
    _env_defaults = {"deep_seek_keys": os.getenv("DEEP_SEEK_KEYS")}
else:
    _env_defaults = {}

settings = Settings(**_env_defaults)
settings._fill_aliases()
