# akong-agent-base · 对外契约 (CONTRACTS)

本仓对下游公开的 import 表面 · 改动这里 = 影响下游所有 agent backend。

## 上游依赖

无 (基础库 · 站在 fastapi/cryptography/dashscope 之上)。

## 下游依赖 (谁用我)

| 仓 | 用我的什么 | 状态 |
|---|---|---|
| `mail-dayou-agent` | (规划) 切上来用 6 个模块 · v0.1 切 | #133 |
| `studio-xiaohua-agent` | (规划) 切上来 | #133 |
| `kb-xiaozhi-agent` | (规划) 切上来 | #133 |
| `cs-xiaoke-agent` | (规划) 切上来 | #133 |
| `ops-xiaozhang-agent` | (规划) 切上来 | #133 |
| `brand-akong-agent` | (规划) 切上来 (router) | #133 |

## 公开 API (改这里就要扫下游)

### `akong_agent_base.db`
- `db.init() -> None` 启动调一次 · 幂等 · 创通用 chat schema
- `db.exec_script(sql: str) -> None` agent 注入自己额外 schema
- `db.conn() -> ContextManager[sqlite3.Connection]` row_factory=Row · WAL
- `db.now_ts() -> int` 当前 unix 秒
- `db.audit(user_id, action, slug?, detail?)` 写 audit_log

### `akong_agent_base.crypto`
- `encrypt(user_id: str, plaintext: str) -> str` 返 base64
- `decrypt(user_id: str, ciphertext: str) -> str`
- `gen_master_key() -> str` CLI 一次性

### `akong_agent_base.chat_store`
- `store_message(user_id, role, content) -> int`
- `list_messages(user_id, limit=200) -> list[dict]` 带 topic_break / created_at
- `build_llm_context(user_id) -> list[dict]` LLM 用 (summary + 最近)
- `mark_topic_break(user_id) -> int`
- `async maybe_compress(user_id, model="deepseek-v4-flash") -> None`

### `akong_agent_base.middleware`
- `require_user(x_user_id: str | None = Header(None)) -> str` FastAPI Depends · 401 if missing/invalid

### `akong_agent_base.llm_runner`
- `class LLMRunner(tools, tool_impls, system_prompt_loader, model="deepseek-v4-pro", dashscope_key_resolver=None, max_tool_rounds=5)`
- `LLMRunner.chat_turn(user_id: str, messages: list[dict]) -> dict` 返 `{reply, used_tools}`

### `akong_agent_base.routes`
- `register_chat_routes(app: FastAPI, llm_runner: LLMRunner, prefix: str = "/api/chat") -> None`
  - 挂 3 个 endpoint: `POST {prefix}` · `GET {prefix}/history` · `POST {prefix}/topic-break`

## 环境变量契约

| 变量 | 用途 | 必须 |
|---|---|---|
| `AGENT_MASTER_KEY` | Fernet master (32 字节 base64 url-safe) | 是 |
| `DASHSCOPE_API_KEY` | 阿里百炼 deepseek 调用 | 是 |
| `AGENT_NAS_ROOT` | sqlite 路径 (default `/mnt/nas/agent/`) | 否 |
| `AGENT_DB_NAME` | sqlite 文件名 (default `agent.sqlite`) | 否 |

## 改动影响 SOP (lead 自检)

改任何 § 公开 API 段 → 所有下游 agent backend 都要跟改。
改环境变量名 → 所有 deploy.sh / vault 都要跟改。
新增字段不破 (向后兼容) · 重命名/删除一律 break。
