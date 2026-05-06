"""acceptance#3a · crypto.encrypt/decrypt round-trip + per-user 隔离."""
from __future__ import annotations
import pytest

from akong_agent_base import crypto


def test_encrypt_decrypt_round_trip():
    user = "user-abcdef12"
    plain = "hello 阿空大邮 · app-password-123"
    cipher = crypto.encrypt(user, plain)
    assert cipher != plain
    assert crypto.decrypt(user, cipher) == plain


def test_per_user_isolation():
    """A 加密的 cipher · B 解不出 (per-user 衍生 key)."""
    a, b = "alice123abc", "bob123abcde"
    cipher = crypto.encrypt(a, "secret")
    with pytest.raises(Exception):
        crypto.decrypt(b, cipher)


def test_gen_master_key_format():
    k = crypto.gen_master_key()
    # 32 字节 base64 url-safe → 长度 44 (含 padding)
    assert len(k) == 44
