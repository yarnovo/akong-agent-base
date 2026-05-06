"""FastAPI X-User-ID middleware · 抽成 Depends 用法。

用法:

    from fastapi import FastAPI, Depends
    from akong_agent_base import require_user

    app = FastAPI()

    @app.get("/api/me/data")
    def my_data(user_id: str = Depends(require_user)):
        ...

策略:
- header 缺失 / < 8 字符 → 401
- 调用方拿到 str 类型 user_id 直接用
"""
from __future__ import annotations
from fastapi import Header, HTTPException


MIN_USER_ID_LEN = 8


def require_user(x_user_id: str | None = Header(None)) -> str:
    """FastAPI dependency · 校验 X-User-ID header · 返 user_id。

    X-User-ID 缺失或太短 (< 8 字符) → 401。
    """
    if not x_user_id or len(x_user_id) < MIN_USER_ID_LEN:
        raise HTTPException(401, f"X-User-ID header missing or invalid (≥{MIN_USER_ID_LEN} chars)")
    return x_user_id
