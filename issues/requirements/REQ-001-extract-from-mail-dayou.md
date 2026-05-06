# REQ-001 · 从 mail-dayou-agent v0.1 抽出通用 backend 模块

- **状态**: open
- **assignee**: akong-agent-base-maintainer (待 TeamCreate)
- **parent**: 老板 5-7 抽象决策 (mail-dayou v0.1 跑通 → 抽给所有 agent 用)
- **base branch**: main (v0.0 骨架已推)
- **branch**: req-001-extract

## 背景

mail-dayou-agent (`~/.claude/repos/mail-dayou-agent/`) v0.1 已跑通:
- chat 历史持久化 (sqlite WAL · per-user)
- 自动压缩 (deepseek-v4-flash · 异步)
- per-user HKDF Fernet 加密
- LLM tool calling (deepseek-v4-pro · 5 轮 loop · 7 个 tool)
- FastAPI X-User-ID middleware

后续 5+ agent (小喜 / 小巧 / 小知 / 小克 / 小张 / 大邮 自己) 都需复用这套 · 各自 hardcode = 改 1 处跟 6 处 = 反 DRY。

## 范围 (抽什么 + 不抽什么)

### 抽 (akong-agent-base/src/akong_agent_base/)

| 模块 | 源 | 改动 |
|---|---|---|
| `db.py` | `dayou_agent/db.py` | 去掉 mailbox_accounts/drafts schema (留 chat_messages/chat_summaries/audit_log)；`AGENT_NAS_ROOT` env 替 `DAYOU_NAS_ROOT`；加 `exec_script(sql)` API 让 agent 注入自己 schema |
| `crypto.py` | `dayou_agent/crypto.py` | `AGENT_MASTER_KEY` env 替 `DAYOU_MASTER_KEY`；vault key path 通用化 (env 先 · vault 后) |
| `chat_store.py` | `dayou_agent/chat_store.py` | 几乎直接搬；`SUMMARY_MODEL` 暴露成参数 (default deepseek-v4-flash)；移除 dayou-specific 注释 |
| `middleware.py` | `dayou_agent/server.py::require_user` | 抽成 FastAPI dependency · `from fastapi import Depends; user_id: str = Depends(require_user)` |
| `llm_runner.py` | `dayou_agent/llm_chat.py::chat_turn` | 抽成 `LLMRunner(tools, tool_impls, system_prompt_loader, model, dashscope_key_resolver, max_tool_rounds=5)` 类；`chat_turn(user_id, messages)` 是方法 |
| `routes.py` | `server.py::chat / chat_history / chat_topic_break` | 抽成 `register_chat_routes(app, llm_runner, prefix="/api/chat")` factory |

### 不抽 (留在 dayou)

- `mailbox_accounts` / `drafts` schema (dayou-specific)
- `imap_client.py` / `smtp_client.py` / `providers.py` (dayou 业务逻辑)
- `TOOLS` 数组 + 7 个 `_tool_*` 实现 (dayou 业务逻辑)
- workspace/ SOUL/IDENTITY 加载 (agent 各自维护)

## acceptance (lead 验收 · 1:1 对账)

1. **pyproject.toml**: `name = "akong-agent-base"` · `version = "0.1.0"` · 跑 `uv build` 不报错。
2. **6 个模块齐**: `src/akong_agent_base/{db,crypto,chat_store,middleware,llm_runner,routes}.py` 都存在 · `from akong_agent_base import db, crypto, chat_store, require_user, LLMRunner, register_chat_routes` 全部可 import。
3. **tests 跑通**: `uv run pytest -v` 全绿 · 至少覆盖 (a) crypto.encrypt/decrypt round-trip · (b) chat_store.store_message + list_messages · (c) chat_store.build_llm_context with summary · (d) require_user 拒空 user_id (401) · (e) LLMRunner 给假 tool 返回模拟 result。
4. **README 演示用法**: 至少给一个最小 FastAPI 接入示例 · `register_chat_routes` 三行接通。
5. **env 通用化**: 不留任何 `DAYOU_` 字样 · 全用 `AGENT_` prefix。

## 流程 (不偏离)

1. base 最新 main · 切 branch `req-001-extract`
2. cp + refactor 6 模块
3. 写 tests
4. 写 README (含用法示例)
5. local: `uv sync && uv run pytest -v` 全绿
6. push branch + 提 PR (对 main)
7. 完工后按 4 问格式报 lead (link / commit / pytest 输出粘贴 / acceptance ✓/❌ 1:1)

## 不在范围 (后续 task)

- mail-dayou-agent 切上来 (#133)
- 小喜 / 小巧 / 小知 / 小克 / 小张 backend 切上来 (#133)
- v0.2 拆 RDS (远期)
