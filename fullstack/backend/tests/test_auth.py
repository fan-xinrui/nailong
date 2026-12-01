import uuid

import pytest
from fastapi.testclient import TestClient

from elderbuddy_api.main import app

client = TestClient(app)


@pytest.fixture
def phone():
    return "13" + uuid.uuid4().hex[:9]


def test_register_login_me_refresh_logout(phone):
    # 注册
    r = client.post(
        "/api/v1/auth/register",
        json={
            "phone": phone,
            "password": "secret123",
            "display_name": "测试老人",
            "role": "elder",
        },
    )
    assert r.status_code == 201, r.text
    user = r.json()
    assert user["phone"] == phone
    assert user["role"] == "elder"
    assert "hashed_password" not in user

    # 重复注册 -> 409
    r2 = client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "secret123", "display_name": "重复"},
    )
    assert r2.status_code == 409

    # 错误密码 -> 401
    bad = client.post(
        "/api/v1/auth/login", json={"phone": phone, "password": "wrongpass"}
    )
    assert bad.status_code == 401

    # 登录
    login = client.post(
        "/api/v1/auth/login", json={"phone": phone, "password": "secret123"}
    )
    assert login.status_code == 200, login.text
    tokens = login.json()
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"] and tokens["refresh_token"]
    access = tokens["access_token"]
    refresh = tokens["refresh_token"]

    # me
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200, me.text
    assert me.json()["id"] == user["id"]

    # 无 token -> 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # 刷新（轮换）
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert ref.status_code == 200, ref.text
    new_tokens = ref.json()
    # 旧 refresh 再刷新 -> 401
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": refresh}
        ).status_code
        == 401
    )
    # 新 access 可用
    me2 = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert me2.status_code == 200

    # 退出
    out = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert out.status_code == 200, out.text
    # 退出后 refresh 作废
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": new_tokens["refresh_token"]},
        ).status_code
        == 401
    )


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "healthy"
