"""pytest fixtures · 用 tmp_path 做 sqlite + 假 master key 隔离。"""
from __future__ import annotations
import base64
import os
from pathlib import Path

import pytest

from akong_agent_base import db


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """每个测试用独立 NAS 路径 + 独立 master key · 不污染 home / 真 NAS."""
    # 32 字节 base64 url-safe master key
    fake_master = base64.urlsafe_b64encode(b"\x01" * 32).decode("ascii")
    monkeypatch.setenv("AGENT_MASTER_KEY", fake_master)
    monkeypatch.setenv("AGENT_NAS_ROOT", str(tmp_path))
    monkeypatch.setenv("AGENT_DB_NAME", "test.sqlite")
    monkeypatch.setenv("AGENT_USE_NAS", "1")
    # 测试用 dummy dashscope key (只测 stub · 不真调网络)
    monkeypatch.setenv("DASHSCOPE_API_KEY", "sk-test-fake")
    db.reset_db_path_cache()
    db.init()
    yield
    db.reset_db_path_cache()
