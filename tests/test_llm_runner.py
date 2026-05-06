"""acceptance#3e · LLMRunner 给 skill 返回模拟 result · 不真调 dashscope。

v0.2: LLMRunner 砍 hardcode tools · 走 skills 参数 (老板 5-7 拍最佳设计)。
"""
from __future__ import annotations
from unittest.mock import patch, MagicMock

from akong_agent_base import LLMRunner, Skill


def _make_skill(name: str = "echo") -> Skill:
    """构造一个 echo skill · 1 tool + impl。"""
    def _impl(args: dict, user_id: str) -> dict:
        return {"echoed": args.get("text"), "user": user_id}

    return Skill(
        name=name,
        description=f"{name} skill 测试用",
        prompt=f"{name} 规则: 真发请二次确认",
        tools=[{
            "type": "function",
            "function": {
                "name": "echo",
                "description": "echo back",
                "parameters": {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                    "required": ["text"],
                },
            },
        }],
        tool_impls={"echo": _impl},
    )


def test_llm_runner_loads_skills_into_tools_and_prompt():
    """LLMRunner 启动时拍平 skills · tools / impls / prompt 全在。"""
    runner = LLMRunner(
        skills=[_make_skill()],
        base_prompt_loader=lambda: "你是测试 agent",
    )
    assert len(runner.tools) == 1
    assert "echo" in runner.tool_impls
    sys = runner._build_system_prompt()
    assert "你是测试 agent" in sys
    assert "### Skill: echo" in sys
    assert "二次确认" in sys


def test_llm_runner_no_tool_call_returns_reply():
    """LLM 第一轮就给 final reply (没 tool_calls) → 直接返."""
    runner = LLMRunner(
        skills=[_make_skill()],
        base_prompt_loader=lambda: "测试",
        dashscope_key_resolver=lambda: "fake",
    )

    fake_rsp = MagicMock()
    fake_rsp.status_code = 200
    fake_rsp.output.choices = [MagicMock(message={"role": "assistant", "content": "hello back"})]

    with patch("akong_agent_base.llm_runner.Generation.call", return_value=fake_rsp):
        r = runner.chat_turn("user-12345abc", [{"role": "user", "content": "hi"}])
    assert r["reply"] == "hello back"
    assert r["used_tools"] == []


def test_llm_runner_one_tool_round_then_final():
    """第 1 轮 LLM 调 echo · 第 2 轮 final reply。"""
    runner = LLMRunner(
        skills=[_make_skill()],
        base_prompt_loader=lambda: "测试",
        dashscope_key_resolver=lambda: "fake",
    )

    rsp_round1 = MagicMock()
    rsp_round1.status_code = 200
    rsp_round1.output.choices = [MagicMock(message={
        "role": "assistant", "content": "",
        "tool_calls": [{"id": "c1", "function": {"name": "echo", "arguments": '{"text":"ping"}'}}],
    })]
    rsp_round2 = MagicMock()
    rsp_round2.status_code = 200
    rsp_round2.output.choices = [MagicMock(message={"role": "assistant", "content": "echo done · ping"})]

    with patch("akong_agent_base.llm_runner.Generation.call", side_effect=[rsp_round1, rsp_round2]):
        r = runner.chat_turn("user-12345abc", [{"role": "user", "content": "echo ping"}])

    assert r["reply"] == "echo done · ping"
    assert len(r["used_tools"]) == 1
    assert r["used_tools"][0]["name"] == "echo"
    assert r["used_tools"][0]["args"] == {"text": "ping"}
    assert r["used_tools"][0]["result"] == {"echoed": "ping", "user": "user-12345abc"}


def test_llm_runner_unknown_tool_returns_error_in_result():
    """LLM 调没注册的 tool · result 含 error · 不抛。"""
    runner = LLMRunner(
        skills=[_make_skill()],
        base_prompt_loader=lambda: "测试",
        dashscope_key_resolver=lambda: "fake",
    )

    rsp_round1 = MagicMock()
    rsp_round1.status_code = 200
    rsp_round1.output.choices = [MagicMock(message={
        "role": "assistant", "content": "",
        "tool_calls": [{"id": "cx", "function": {"name": "ghost", "arguments": "{}"}}],
    })]
    rsp_round2 = MagicMock()
    rsp_round2.status_code = 200
    rsp_round2.output.choices = [MagicMock(message={"role": "assistant", "content": "fail"})]

    with patch("akong_agent_base.llm_runner.Generation.call", side_effect=[rsp_round1, rsp_round2]):
        r = runner.chat_turn("user-12345abc", [{"role": "user", "content": "?"}])

    assert any("error" in t["result"] and "unknown tool" in t["result"]["error"] for t in r["used_tools"])


def test_llm_runner_dashscope_error_returns_reply_not_raise():
    """LLM 接口非 200 → reply 含错误信息 · 不抛。"""
    runner = LLMRunner(
        skills=[_make_skill()],
        base_prompt_loader=lambda: "测试",
        dashscope_key_resolver=lambda: "fake",
    )

    rsp = MagicMock()
    rsp.status_code = 500
    rsp.message = "boom"

    with patch("akong_agent_base.llm_runner.Generation.call", return_value=rsp):
        r = runner.chat_turn("user-12345abc", [{"role": "user", "content": "?"}])
    assert "boom" in r["reply"]
    assert r["used_tools"] == []


def test_llm_runner_empty_skills_no_skill_section_in_prompt():
    """无 skill 时 prompt 不带 ## 已装 skills 段 (干净)."""
    runner = LLMRunner(
        skills=[],
        base_prompt_loader=lambda: "你是 minimal agent",
    )
    sys = runner._build_system_prompt()
    assert sys == "你是 minimal agent"
    assert "已装 skills" not in sys
