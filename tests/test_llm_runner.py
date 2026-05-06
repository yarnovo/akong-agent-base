"""acceptance#3e · LLMRunner 给假 tool 返回模拟 result."""
from __future__ import annotations
from unittest.mock import patch, MagicMock

from akong_agent_base import LLMRunner


FAKE_TOOLS = [
    {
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
    },
]


def _fake_impl(args: dict, user_id: str) -> dict:
    return {"echoed": args.get("text"), "user": user_id}


def test_llm_runner_no_tool_call_returns_reply():
    """LLM 第一轮就给 final reply (没 tool_calls) → 直接返."""
    runner = LLMRunner(
        tools=FAKE_TOOLS,
        tool_impls={"echo": _fake_impl},
        system_prompt_loader=lambda: "你是测试 agent",
    )

    fake_rsp = MagicMock()
    fake_rsp.status_code = 200
    fake_rsp.output.choices = [MagicMock(message={"role": "assistant", "content": "hello back"})]

    with patch("akong_agent_base.llm_runner.Generation.call", return_value=fake_rsp):
        r = runner.chat_turn("user-12345abc", [{"role": "user", "content": "hi"}])
    assert r["reply"] == "hello back"
    assert r["used_tools"] == []


def test_llm_runner_one_tool_round_then_final():
    """第 1 轮 LLM 调 echo tool · 第 2 轮 LLM 给 final reply."""
    runner = LLMRunner(
        tools=FAKE_TOOLS,
        tool_impls={"echo": _fake_impl},
        system_prompt_loader=lambda: "你是测试 agent",
    )

    # 轮 1: 返 tool_calls
    rsp_round1 = MagicMock()
    rsp_round1.status_code = 200
    rsp_round1.output.choices = [MagicMock(message={
        "role": "assistant",
        "content": "",
        "tool_calls": [{
            "id": "call-1",
            "function": {"name": "echo", "arguments": '{"text":"ping"}'},
        }],
    })]

    # 轮 2: 没 tool_calls · final
    rsp_round2 = MagicMock()
    rsp_round2.status_code = 200
    rsp_round2.output.choices = [MagicMock(message={
        "role": "assistant",
        "content": "echo done · ping",
    })]

    with patch("akong_agent_base.llm_runner.Generation.call",
               side_effect=[rsp_round1, rsp_round2]):
        r = runner.chat_turn("user-12345abc", [{"role": "user", "content": "echo ping"}])

    assert r["reply"] == "echo done · ping"
    assert len(r["used_tools"]) == 1
    assert r["used_tools"][0]["name"] == "echo"
    assert r["used_tools"][0]["args"] == {"text": "ping"}
    assert r["used_tools"][0]["result"] == {"echoed": "ping", "user": "user-12345abc"}


def test_llm_runner_unknown_tool_returns_error_in_result():
    """LLM 调了未注册的 tool → result 含 error · 不抛."""
    runner = LLMRunner(
        tools=FAKE_TOOLS,
        tool_impls={"echo": _fake_impl},
        system_prompt_loader=lambda: "测试",
    )

    rsp_round1 = MagicMock()
    rsp_round1.status_code = 200
    rsp_round1.output.choices = [MagicMock(message={
        "role": "assistant",
        "content": "",
        "tool_calls": [{
            "id": "call-x",
            "function": {"name": "not_registered", "arguments": "{}"},
        }],
    })]
    rsp_round2 = MagicMock()
    rsp_round2.status_code = 200
    rsp_round2.output.choices = [MagicMock(message={"role": "assistant", "content": "fail"})]

    with patch("akong_agent_base.llm_runner.Generation.call",
               side_effect=[rsp_round1, rsp_round2]):
        r = runner.chat_turn("user-12345abc", [{"role": "user", "content": "?"}])

    assert any("error" in t["result"] and "unknown tool" in t["result"]["error"]
               for t in r["used_tools"])


def test_llm_runner_dashscope_error_returns_reply_not_raise():
    """LLM 接口非 200 → reply 含错误信息 · 不抛."""
    runner = LLMRunner(
        tools=FAKE_TOOLS,
        tool_impls={"echo": _fake_impl},
        system_prompt_loader=lambda: "测试",
    )

    rsp = MagicMock()
    rsp.status_code = 500
    rsp.message = "boom"

    with patch("akong_agent_base.llm_runner.Generation.call", return_value=rsp):
        r = runner.chat_turn("user-12345abc", [{"role": "user", "content": "?"}])
    assert "boom" in r["reply"]
    assert r["used_tools"] == []
