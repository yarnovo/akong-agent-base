"""阿空 agent backend 通用基础库。

抽自 mail-dayou-agent v0.1 (老板 5-7 拍 · 抽象出来给所有 agent 复用)。

模块:
- db: sqlite WAL connection + 通用 chat schema
- crypto: per-user HKDF Fernet 加密
- chat_store: chat 历史持久化 + 自动压缩
- middleware: require_user (X-User-ID)
- llm_runner: tool calling 主循环
- routes: register_chat_routes
"""
__version__ = "0.0.1"
