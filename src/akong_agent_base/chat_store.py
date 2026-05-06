"""chat 历史持久化 + 自动压缩 + 新话题分隔。

设计 (老板 5-7 拍 · 从 mail-dayou-agent v0.1 抽象):
- 单一持续会话 (没 conversation_id) · 用户一辈子一条流跟 agent 聊
- 老消息 永久存 sqlite · 用户滚屏看完整历史
- LLM 看的: 最新摘要 + 最近 KEEP_RECENT 条未压缩 + topic_break 之后的 · 不爆 context
- 压缩用便宜模型异步 (default deepseek-v4-flash) · chat 不阻塞
- 用户主动"开新话题" → topic_break · LLM 不再带断点之前的 (但 summary 仍带)

调用方需保证 db.init() 已执行。
"""
from __future__ import annotations
import asyncio
import os

import dashscope
from dashscope import Generation

from . import db


COMPRESS_THRESHOLD = 30      # 未压缩消息超此数 · 触发压缩
KEEP_RECENT = 10             # 最近这么多条不压缩 · 留给用户感观连贯
DEFAULT_SUMMARY_MODEL = "deepseek-v4-flash"  # 压缩用便宜快模型 (老板 5-7 拍)

DEFAULT_SUMMARY_PROMPT = (
    "你是对话摘要器 · 把下面对话浓缩成一段中文摘要 · 重点保留:\n"
    "1. 用户提过的偏好 / 习惯 / 关键事实\n"
    "2. 未完成的事项 (待办 / 待回 / 待确认)\n"
    "3. 用户身份 / 配置类信息\n"
    "不要细节寒暄 · 不超过 200 字。\n\n"
)


def _resolve_dashscope_key() -> str:
    if k := os.getenv("DASHSCOPE_API_KEY"):
        return k
    raise RuntimeError("DASHSCOPE_API_KEY 没配")


def store_message(user_id: str, role: str, content: str) -> int:
    """存一条 message · 返回 id."""
    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO chat_messages(user_id, role, content, created_at) VALUES (?,?,?,?)",
            (user_id, role, content, db.now_ts()),
        )
        return cur.lastrowid


def mark_topic_break(user_id: str, marker_text: str = "─── 新话题 ───") -> int:
    """用户点'开新话题' · 加一条 system 占位 · topic_break=1 · 返 id."""
    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO chat_messages(user_id, role, content, topic_break, created_at) VALUES (?,?,?,?,?)",
            (user_id, "system", marker_text, 1, db.now_ts()),
        )
        return cur.lastrowid


def list_messages(user_id: str, limit: int = 200) -> list[dict]:
    """前端启动 拉全量历史 · 含 topic_break."""
    with db.conn() as c:
        rows = c.execute(
            """SELECT id, role, content, topic_break, created_at
               FROM chat_messages
               WHERE user_id=?
               ORDER BY created_at ASC
               LIMIT ?""",
            (user_id, limit),
        ).fetchall()
    return [
        {"id": r["id"], "role": r["role"], "content": r["content"],
         "topic_break": bool(r["topic_break"]), "created_at": r["created_at"]}
        for r in rows
    ]


def build_llm_context(user_id: str) -> list[dict]:
    """给 LLM 用的 messages 数组 · 不是给前端的全量历史。

    包含:
    1. 最新 summary (作为 system 注入 · 提示 LLM 之前发生了啥)
    2. 最近 topic_break 之后的所有未压缩消息 (按时间序)
       · 没 topic_break 就拿最近 KEEP_RECENT 条
    """
    with db.conn() as c:
        sum_row = c.execute(
            "SELECT content, cover_until_id FROM chat_summaries WHERE user_id=? ORDER BY created_at DESC LIMIT 1",
            (user_id,),
        ).fetchone()

        tb = c.execute(
            "SELECT id FROM chat_messages WHERE user_id=? AND topic_break=1 ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()

        if tb:
            rows = c.execute(
                """SELECT role, content FROM chat_messages
                   WHERE user_id=? AND id > ? AND role != 'system'
                   ORDER BY id""",
                (user_id, tb["id"]),
            ).fetchall()
        else:
            rows = c.execute(
                """SELECT role, content FROM (
                     SELECT role, content, id FROM chat_messages
                     WHERE user_id=? AND role != 'system' AND (compressed_at IS NULL)
                     ORDER BY id DESC LIMIT ?
                   ) ORDER BY id""",
                (user_id, KEEP_RECENT),
            ).fetchall()

    out: list[dict] = []
    if sum_row:
        out.append({
            "role": "system",
            "content": f"[之前对话摘要] {sum_row['content']}",
        })
    out.extend({"role": r["role"], "content": r["content"]} for r in rows)
    return out


async def maybe_compress(
    user_id: str,
    model: str = DEFAULT_SUMMARY_MODEL,
    prompt_prefix: str = DEFAULT_SUMMARY_PROMPT,
) -> None:
    """异步触发 · chat 完后调 · 不阻塞用户。

    检查未压缩消息数 · 超阈值 → 压缩最早部分 → 写 summary · 标记 compressed_at。
    """
    with db.conn() as c:
        cnt = c.execute(
            "SELECT COUNT(*) AS n FROM chat_messages WHERE user_id=? AND compressed_at IS NULL AND role != 'system'",
            (user_id,),
        ).fetchone()
        if cnt["n"] < COMPRESS_THRESHOLD:
            return
        to_compress_count = cnt["n"] - KEEP_RECENT
        rows = c.execute(
            """SELECT id, role, content FROM chat_messages
               WHERE user_id=? AND compressed_at IS NULL AND role != 'system'
               ORDER BY id ASC LIMIT ?""",
            (user_id, to_compress_count),
        ).fetchall()
        if not rows:
            return
        oldest_id = rows[-1]["id"]

        prev_sum = c.execute(
            "SELECT content FROM chat_summaries WHERE user_id=? ORDER BY created_at DESC LIMIT 1",
            (user_id,),
        ).fetchone()

    convo_text = "\n".join(f"[{r['role']}] {r['content']}" for r in rows)
    prompt = prompt_prefix
    if prev_sum:
        prompt += f"之前已有摘要:\n{prev_sum['content']}\n\n现在追加这批新对话:\n"
    prompt += convo_text

    dashscope.api_key = _resolve_dashscope_key()
    try:
        rsp = await asyncio.to_thread(
            Generation.call,
            model=model,
            messages=[{"role": "user", "content": prompt}],
            result_format="message",
        )
        if rsp.status_code != 200:
            print(f"[compress] {model} error: {rsp.message}")
            return
        new_summary = rsp.output.choices[0].message.content
    except Exception as e:
        print(f"[compress] {type(e).__name__}: {e}")
        return

    with db.conn() as c:
        c.execute(
            "INSERT INTO chat_summaries(user_id, cover_until_id, content, created_at) VALUES (?,?,?,?)",
            (user_id, oldest_id, new_summary, db.now_ts()),
        )
        c.execute(
            "UPDATE chat_messages SET compressed_at=? WHERE user_id=? AND id<=? AND compressed_at IS NULL",
            (db.now_ts(), user_id, oldest_id),
        )
    print(f"[compress] user={user_id} 压缩 {to_compress_count} 条 · summary {len(new_summary)} 字")
