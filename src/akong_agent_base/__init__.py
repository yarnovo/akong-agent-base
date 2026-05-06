"""阿空 agent backend 通用基础库。

抽自 mail-dayou-agent v0.1 (老板 5-7 拍 · 抽给所有 agent 复用)。
"""
__version__ = "0.1.0"

from . import db, crypto, chat_store
from .middleware import require_user
from .llm_runner import LLMRunner
from .routes import register_chat_routes

__all__ = [
    "db",
    "crypto",
    "chat_store",
    "require_user",
    "LLMRunner",
    "register_chat_routes",
]
