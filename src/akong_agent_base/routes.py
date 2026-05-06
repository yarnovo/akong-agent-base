"""FastAPI chat 路由注册器 · 给 agent 一句话挂上 3 个 endpoint。

用法:

    from fastapi import FastAPI
    from akong_agent_base import LLMRunner, register_chat_routes

    app = FastAPI()
    runner = LLMRunner(tools=..., tool_impls=..., system_prompt_loader=...)
    register_chat_routes(app, runner)  # 默认 prefix /api/chat

挂的 endpoint:
- POST {prefix}            : 跟 agent 聊一轮 · backend 自管历史 · 自动压缩
- GET  {prefix}/history    : 拉全量历史 (含 topic_break) · 渲染分隔线
- POST {prefix}/topic-break: 用户开新话题 · LLM 不再带断点之前 (但 summary 仍带)
"""
from __future__ import annotations
import asyncio

from fastapi import Depends, FastAPI
from pydantic import BaseModel, Field

from . import chat_store
from .llm_runner import LLMRunner
from .middleware import require_user


class _ChatReq(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000,
                      description="用户最新一条消息 · 历史从 backend 读")


def register_chat_routes(
    app: FastAPI,
    llm_runner: LLMRunner,
    prefix: str = "/api/chat",
) -> None:
    """挂 3 个 chat endpoint 到 app · prefix 可定制。"""

    @app.post(prefix)
    async def chat(req: _ChatReq, user_id: str = Depends(require_user)):
        """跟 agent 聊 · backend 自管历史 · 自动压缩。

        流程:
        1. 存 user message
        2. 从 backend 加载 LLM context (摘要 + 最近 / topic_break 之后)
        3. 调 LLM (tool calling)
        4. 存 agent reply
        5. 异步触发压缩 (if 未压缩 > THRESHOLD)
        """
        chat_store.store_message(user_id, "user", req.text)
        llm_msgs = chat_store.build_llm_context(user_id)
        result = llm_runner.chat_turn(user_id, llm_msgs)
        if result.get("reply"):
            chat_store.store_message(user_id, "assistant", result["reply"])
        asyncio.create_task(chat_store.maybe_compress(user_id))
        return result

    @app.get(f"{prefix}/history")
    def chat_history(user_id: str = Depends(require_user), limit: int = 200):
        """前端启动 拉所有历史 (含 topic_break) · 渲染时遇 topic_break 插入分隔线."""
        return chat_store.list_messages(user_id, limit=limit)

    @app.post(f"{prefix}/topic-break")
    def chat_topic_break(user_id: str = Depends(require_user)):
        """用户点 ⋮ → 开新话题 · 加分隔 · LLM 不再带断点之前 (但 summary 还带)."""
        msg_id = chat_store.mark_topic_break(user_id)
        return {"ok": True, "marker_id": msg_id}
