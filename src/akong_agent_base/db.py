"""SQLite per FC instance · WAL 模式 · path 走 NAS 或本地 dev fallback。

通用 schema (所有 agent 共用):
- chat_messages: chat 历史 (per user · 单一持续会话)
- chat_summaries: LLM 用的压缩摘要
- audit_log: 通用操作审计

agent-specific schema 通过 `exec_script(sql)` 注入 (e.g. mail-dayou 加 mailbox_accounts/drafts)。

env:
- AGENT_NAS_ROOT  默认 `/mnt/nas/agent`
- AGENT_DB_NAME   默认 `agent.sqlite`
- AGENT_USE_NAS   1 = 强制 NAS 路径 (即使目录不存在也建)

v0.1: 1 FC instance + WAL 扛并发 (per-user 操作串行 · 用户间 ok)
v0.2: 拆 RDS · API 不破
"""
from __future__ import annotations
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


def _db_path() -> Path:
    """NAS 优先 · 本地 dev fallback ~/.akong-agent/<db_name>。"""
    db_name = os.environ.get("AGENT_DB_NAME", "agent.sqlite")
    nas = os.environ.get("AGENT_NAS_ROOT", "/mnt/nas/agent")
    nas_path = Path(nas)
    if nas_path.exists() or os.environ.get("AGENT_USE_NAS") == "1":
        nas_path.mkdir(parents=True, exist_ok=True)
        return nas_path / db_name
    # dev fallback
    home = Path.home() / ".akong-agent"
    home.mkdir(parents=True, exist_ok=True)
    return home / db_name


_DB_PATH: Path | None = None


def db_path() -> Path:
    global _DB_PATH
    if _DB_PATH is None:
        _DB_PATH = _db_path()
    return _DB_PATH


def reset_db_path_cache() -> None:
    """测试用 · 让 env 改了之后重新解析路径。"""
    global _DB_PATH
    _DB_PATH = None


@contextmanager
def conn():
    c = sqlite3.connect(db_path(), isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
    finally:
        c.close()


_COMMON_SCHEMA = """
-- chat 历史 (per user · 单一持续会话 · 没 conversation_id)
CREATE TABLE IF NOT EXISTS chat_messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         TEXT NOT NULL,
    role            TEXT NOT NULL,                  -- user / assistant / system
    content         TEXT NOT NULL,
    topic_break     INTEGER NOT NULL DEFAULT 0,     -- 1 = 这条之后是"新话题" (不影响内容 · 只是分隔)
    compressed_at   INTEGER,                         -- 已被压缩 → 进 summary 的时间 (LLM 不再看 · 但 user 还能看)
    created_at      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_user_created ON chat_messages(user_id, created_at);

-- 压缩摘要 (LLM 用 · 替老消息 · 用户看不见)
CREATE TABLE IF NOT EXISTS chat_summaries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         TEXT NOT NULL,
    cover_until_id  INTEGER NOT NULL,               -- 这个 summary 覆盖了 chat_messages.id <= 此值
    content         TEXT NOT NULL,                   -- 摘要文本
    created_at      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sum_user ON chat_summaries(user_id, created_at DESC);

-- 通用操作审计
CREATE TABLE IF NOT EXISTS audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         TEXT NOT NULL,
    action          TEXT NOT NULL,
    slug            TEXT,
    detail          TEXT,
    created_at      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id, created_at DESC);
"""


def init() -> None:
    """启动调一次 · 幂等 · 创通用 chat schema。"""
    with conn() as c:
        c.executescript(_COMMON_SCHEMA)


def exec_script(sql: str) -> None:
    """agent 注入自己 agent-specific schema (e.g. mailbox_accounts / drafts)。

    幂等性由调用方保证 (推荐用 `CREATE TABLE IF NOT EXISTS ...`)。
    """
    with conn() as c:
        c.executescript(sql)


def now_ts() -> int:
    return int(time.time())


def audit(user_id: str, action: str, slug: str | None = None, detail: str | None = None) -> None:
    with conn() as c:
        c.execute(
            "INSERT INTO audit_log(user_id, action, slug, detail, created_at) VALUES (?,?,?,?,?)",
            (user_id, action, slug, detail, now_ts()),
        )
