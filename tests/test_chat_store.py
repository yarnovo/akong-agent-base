"""acceptance#3b/c · chat_store 持久化 + build_llm_context 含 summary."""
from __future__ import annotations
from akong_agent_base import chat_store, db


USER = "user-test-1234"


def test_store_and_list_messages():
    mid1 = chat_store.store_message(USER, "user", "你好大邮")
    mid2 = chat_store.store_message(USER, "assistant", "你好 · 我是阿空大邮")
    assert mid1 < mid2
    msgs = chat_store.list_messages(USER)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == "你好大邮"
    assert msgs[0]["topic_break"] is False
    assert msgs[1]["role"] == "assistant"


def test_mark_topic_break_inserts_marker():
    chat_store.store_message(USER, "user", "msg-1")
    bid = chat_store.mark_topic_break(USER)
    chat_store.store_message(USER, "user", "msg-after-break")
    msgs = chat_store.list_messages(USER)
    assert any(m["id"] == bid and m["topic_break"] is True for m in msgs)


def test_build_llm_context_with_summary():
    """summary 存在 → 出现在 LLM context 第一条 system."""
    # 写 1 条 message + 1 条 summary
    chat_store.store_message(USER, "user", "新一轮问题")
    with db.conn() as c:
        c.execute(
            "INSERT INTO chat_summaries(user_id, cover_until_id, content, created_at) VALUES (?,?,?,?)",
            (USER, 0, "用户挂了 work 邮箱 me@gmail.com · 偏好简洁回信", db.now_ts()),
        )
    ctx = chat_store.build_llm_context(USER)
    assert len(ctx) >= 2
    assert ctx[0]["role"] == "system"
    assert "[之前对话摘要]" in ctx[0]["content"]
    assert "work 邮箱" in ctx[0]["content"]
    # 后面还有真消息
    assert any(m["role"] == "user" and m["content"] == "新一轮问题" for m in ctx[1:])


def test_build_llm_context_after_topic_break():
    """topic_break 之后的消息只带断点之后的."""
    chat_store.store_message(USER, "user", "old-1")
    chat_store.store_message(USER, "assistant", "old-2")
    chat_store.mark_topic_break(USER)
    chat_store.store_message(USER, "user", "new-after-break")
    ctx = chat_store.build_llm_context(USER)
    contents = [m["content"] for m in ctx if m["role"] != "system"]
    assert "new-after-break" in contents
    assert "old-1" not in contents
    assert "old-2" not in contents


def test_db_exec_script_for_agent_specific_schema():
    """agent 注入自己 schema · 跟通用 chat 表共存."""
    db.exec_script("""
    CREATE TABLE IF NOT EXISTS my_agent_thing (
        id INTEGER PRIMARY KEY,
        note TEXT
    );
    """)
    with db.conn() as c:
        c.execute("INSERT INTO my_agent_thing(note) VALUES (?)", ("hello",))
        row = c.execute("SELECT note FROM my_agent_thing").fetchone()
    assert row["note"] == "hello"
