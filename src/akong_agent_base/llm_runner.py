"""LLM tool calling 主循环 · 抽自 mail-dayou-agent v0.1 chat_turn。

agent 只需提供:
- tools (function calling JSON schema 数组)
- tool_impls (name -> callable(args, user_id) -> dict)
- system_prompt_loader (callable() -> str)

运行:
- 多轮 (default 5) tool calling loop · 拿不到 tool_calls 即终态
- LLM 出错 / 超轮 → 返 reply 错误信息 · 不抛异常
- dashscope_key_resolver 缺省时走 env DASHSCOPE_API_KEY
"""
from __future__ import annotations
import json
import os
from typing import Callable

import dashscope
from dashscope import Generation


DEFAULT_MODEL = "deepseek-v4-pro"
DEFAULT_MAX_TOOL_ROUNDS = 5


def _default_dashscope_key() -> str:
    if k := os.getenv("DASHSCOPE_API_KEY"):
        return k
    raise RuntimeError("DASHSCOPE_API_KEY 没配 (或未传 dashscope_key_resolver)")


class LLMRunner:
    """tool calling 主循环 · agent 注入 tools / impls / system prompt loader。

    Args:
        tools: dashscope function-calling 格式 tool schema 数组
        tool_impls: dict[name, callable(args: dict, user_id: str) -> dict]
        system_prompt_loader: 每次 chat_turn 调用 · 返当下 system prompt (允许动态)
        model: dashscope 模型名 · default deepseek-v4-pro
        dashscope_key_resolver: 返 api_key str · 缺省走 env DASHSCOPE_API_KEY
        max_tool_rounds: 最多 tool 轮数 · default 5 · 防死循环
    """

    def __init__(
        self,
        tools: list[dict],
        tool_impls: dict[str, Callable[[dict, str], dict]],
        system_prompt_loader: Callable[[], str],
        model: str = DEFAULT_MODEL,
        dashscope_key_resolver: Callable[[], str] | None = None,
        max_tool_rounds: int = DEFAULT_MAX_TOOL_ROUNDS,
    ) -> None:
        self.tools = tools
        self.tool_impls = tool_impls
        self.system_prompt_loader = system_prompt_loader
        self.model = model
        self.dashscope_key_resolver = dashscope_key_resolver or _default_dashscope_key
        self.max_tool_rounds = max_tool_rounds

    def chat_turn(self, user_id: str, messages: list[dict]) -> dict:
        """单轮 chat · 返 {reply, used_tools}。

        messages: [{role: 'user'|'assistant'|'system'|'tool', content: ...}]
        返 {reply: str, used_tools: [{name, args, result}]}
        """
        dashscope.api_key = self.dashscope_key_resolver()
        sys_prompt = self.system_prompt_loader()
        full_msgs = [{"role": "system", "content": sys_prompt}] + messages
        used_tools: list[dict] = []

        for _ in range(self.max_tool_rounds):
            rsp = Generation.call(
                model=self.model,
                messages=full_msgs,
                tools=self.tools,
                result_format="message",
            )
            if rsp.status_code != 200:
                return {"reply": f"LLM 出错: {rsp.message}", "used_tools": used_tools}
            choice = rsp.output.choices[0]
            msg = choice.message
            full_msgs.append(dict(msg))

            tcs = msg.get("tool_calls") if isinstance(msg, dict) else getattr(msg, "tool_calls", None)
            if not tcs:
                content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", "")
                return {"reply": content or "", "used_tools": used_tools}

            for tc in tcs:
                fn = tc["function"] if isinstance(tc, dict) else tc.function
                name = fn["name"] if isinstance(fn, dict) else fn.name
                raw_args = fn["arguments"] if isinstance(fn, dict) else fn.arguments
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except Exception:
                    args = {}
                impl = self.tool_impls.get(name)
                if not impl:
                    result = {"error": f"unknown tool {name}"}
                else:
                    try:
                        result = impl(args, user_id)
                    except Exception as e:
                        result = {"error": f"{type(e).__name__}: {e}"}
                used_tools.append({"name": name, "args": args, "result": result})
                tc_id = tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", "")
                full_msgs.append({
                    "role": "tool",
                    "tool_call_id": tc_id,
                    "content": json.dumps(result, ensure_ascii=False),
                })

        return {"reply": f"(LLM 调 tool 超 {self.max_tool_rounds} 轮 · 异常)", "used_tools": used_tools}
