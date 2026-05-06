"""acceptance#3d · require_user 拒空 / 太短 user_id (401)."""
from __future__ import annotations
import pytest
from fastapi import HTTPException

from akong_agent_base import require_user


def test_require_user_returns_id_for_valid():
    assert require_user("user-12345") == "user-12345"


def test_require_user_rejects_missing():
    with pytest.raises(HTTPException) as exc:
        require_user(None)
    assert exc.value.status_code == 401


def test_require_user_rejects_too_short():
    with pytest.raises(HTTPException) as exc:
        require_user("abc")
    assert exc.value.status_code == 401


def test_require_user_rejects_empty():
    with pytest.raises(HTTPException) as exc:
        require_user("")
    assert exc.value.status_code == 401


def test_require_user_via_fastapi_app():
    """走真 FastAPI app + Depends · 401 时返 JSON."""
    from fastapi import FastAPI, Depends
    from fastapi.testclient import TestClient

    app = FastAPI()

    @app.get("/me")
    def me(user_id: str = Depends(require_user)):
        return {"user_id": user_id}

    client = TestClient(app)
    # 缺 header → 401
    r = client.get("/me")
    assert r.status_code == 401
    # 太短 → 401
    r = client.get("/me", headers={"X-User-ID": "abc"})
    assert r.status_code == 401
    # ok
    r = client.get("/me", headers={"X-User-ID": "user-good-id"})
    assert r.status_code == 200
    assert r.json() == {"user_id": "user-good-id"}
