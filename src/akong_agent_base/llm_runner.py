"""LLM tool calling 主循环 · skill 驱动 (v0.2 砍 hardcode TOOLS · 老板 5-7 拍最佳设计)。

agent 只需提供:
- skills: list[Skill] (discover_skills 扫文件夹自动拿)
- base_prompt_loader: callable() -> str (agent 基础人格 prompt · skill prompts 自动 append)

LLMRunner 拍平所有 skill 的 tools / impls / prompt 给 LLM (eager mode v0.2)。
v0.3 留 lazy mode (use_skill meta-tool · 按需加载 · 省 context)。
"""
from __future__ import annotations
import json
import os
from typing import Callable

import dashscope
from dashscope import Generation

from .skill import Skill, combine_skills


DEFAULT_MODEL = "deepseek-v4-pro"
DEFAULT_MAX_TOOL_ROUNDS = 5


def _default_dashscope_key() -> str:
    if k := os.getenv("DASHSCOPE_API_KEY"):
        return k
    raise RuntimeError("DASHSCOPE_API_KEY 没配 (或未传 dashscope_key_resolver)")


class LLMRunner:
    """tool calling 主循环 · skill 驱动。

    Args:
        skills: list[Skill] · agent 启动时 discover_skills() 拿
        base_prompt_loader: callable() -> str · agent 基础人格 (skill prompts 自动 append 到 system)
        model: dashscope 模型名 · default deepseek-v4-pro
        dashscope_key_resolver: 返 api_key str · 缺省走 env DASHSCOPE_API_KEY
        max_tool_rounds: 最多 tool 轮数 · default 5 · 防死循环
    """

    def __init__(
        self,
        skills: list[Skill],
        base_prompt_loader: Callable[[], str],
        model: str = DEFAULT_MODEL,
        dashscope_key_resolver: Callable[[], str] | None = None,
        max_tool_rounds: int = DEFAULT_MAX_TOOL_ROUNDS,
    ) -> None:
        self.skills = skills
        self.base_prompt_loader = base_prompt_loader
        self.model = model
        self.dashscope_key_resolver = dashscope_key_resolver or _default_dashscope_key
        self.max_tool_rounds = max_tool_rounds
        # 启动时拍平 (skill 不动态加载 · v0.2 eager)
        self.tools, self.tool_impls, self._skill_prompts = combine_skills(skills)

    def _build_system_prompt(self) -> str:
        base = self.base_prompt_loader()
        if self._skill_prompts:
            return f"{base}\n\n## 已装 skills\n\n{self._skill_prompts}"
        return base

    def chat_turn(self, user_id: str, messages: list[dict]) -> dict:
        """单轮 chat · 返 {reply, used_tools}。

        messages: [{role: 'user'|'assistant'|'system'|'tool', content: ...}]
        返 {reply: str, used_tools: [{name, args, result}]}
        """
        dashscope.api_key = self.dashscope_key_resolver()
        sys_prompt = self._build_system_prompt()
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
