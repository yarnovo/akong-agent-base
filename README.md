# akong-agent-base

阿空 agent backend 通用基础库 · 抽自 mail-dayou-agent v0.1。

## 用途

任何阿空 agent (大邮 / 小喜 / 小巧 / 小知 / 小克 / 小张 / 等) 后端共享:
- 多用户 chat 历史持久化 (sqlite WAL · per-user 隔离)
- 自动压缩老对话 (deepseek-v4-flash · 防 LLM context 爆)
- per-user HKDF Fernet 凭证加密
- FastAPI X-User-ID middleware
- LLM tool calling 注册器 (agent 自传 TOOLS + IMPLS)

## 安装

```bash
uv add akong-agent-base
# 或本地 link:
uv add "akong-agent-base @ file:///path/to/akong-agent-base"
```

## 用法

```python
from fastapi import FastAPI, Depends
from akong_agent_base import (
    db, chat_store, crypto,
    require_user,
    register_chat_routes,
    LLMRunner,
)

app = FastAPI()

# 1. 启动初始化 db (WAL · 通用 schema · agent 自加额外表)
MY_AGENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS my_thing (id INTEGER PRIMARY KEY, note TEXT);
"""

@app.on_event("startup")
def _startup():
    db.init()
    db.exec_script(MY_AGENT_SCHEMA)  # agent-specific tables

# 2. 挂 chat endpoint (POST /api/chat / GET /api/chat/history / POST /api/chat/topic-break)
runner = LLMRunner(
    tools=MY_TOOLS,
    tool_impls=MY_TOOL_IMPLS,
    system_prompt_loader=lambda: open("workspace/SOUL.md").read(),
    model="deepseek-v4-pro",
)
register_chat_routes(app, runner)

# 3. middleware: 任何 endpoint 需 user_id
@app.get("/api/me/data")
def my_data(user_id: str = Depends(require_user)):
    ...
```

## 环境变量

| 变量 | 用途 | 必须 |
|---|---|---|
| `AGENT_MASTER_KEY` | Fernet master key (32 字节 base64) | 是 |
| `DASHSCOPE_API_KEY` | 阿里百炼 (deepseek-v4-pro/flash) | 是 |
| `AGENT_NAS_ROOT` | sqlite 路径 (default `/mnt/nas/agent`) | 否 |
| `AGENT_DB_NAME` | sqlite 文件名 (default `agent.sqlite`) | 否 |
| `AGENT_USE_NAS` | `1` 强制走 NAS 路径 (即使目录不存在也建) | 否 |

## 模块

- `db.py` — sqlite WAL connection + chat_messages/chat_summaries/audit_log 通用 schema
- `crypto.py` — per-user HKDF derived Fernet key · `encrypt(user_id, plaintext)` / `decrypt`
- `chat_store.py` — chat 历史持久化 + 自动压缩 (异步) + topic_break 分隔
- `middleware.py` — `require_user` (X-User-ID header dependency · 401 if missing)
- `llm_runner.py` — `LLMRunner(tools, tool_impls, system_prompt_loader)` · 跑 5 轮 tool calling
- `routes.py` — `register_chat_routes(app, llm_runner)` · 挂 chat 三个 endpoint

## 状态

- [x] v0.0 骨架 + 派活 brief
- [x] v0.1 抽 6 模块 + tests + PR (REQ-001)
- [ ] v0.2 mail-dayou + 其他 agent 切上来 (#133)

## License

Internal · 阿空智能科技。
