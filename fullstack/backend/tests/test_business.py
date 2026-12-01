import uuid

import pytest
from fastapi.testclient import TestClient

from elderbuddy_api.main import app

client = TestClient(app)


def _uniq(prefix="13"):
    return prefix + uuid.uuid4().hex[:9]


def _register(phone, name, role="elder"):
    r = client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "secret123", "display_name": name, "role": role},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _token(phone):
    r = client.post("/api/v1/auth/login", json={"phone": phone, "password": "secret123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def test_reminder_crud_and_confirm_flow():
    phone = _uniq()
    _register(phone, "老人甲")
    t = _token(phone)

    # 直接创建
    r = client.post(
        "/api/v1/reminders",
        json={"title": "买药", "remind_at": "2030-01-01T15:00:00", "repeat_rule": "none"},
        headers=_h(t),
    )
    assert r.status_code == 201, r.text
    rid = r.json()["id"]

    # 查询只返回自己的
    lst = client.get("/api/v1/reminders", headers=_h(t)).json()
    assert any(x["id"] == rid for x in lst)

    # 修改状态 -> done
    upd = client.patch(f"/api/v1/reminders/{rid}", json={"status": "done"}, headers=_h(t))
    assert upd.status_code == 200 and upd.json()["status"] == "done"

    # 他人不可见
    other = _uniq()
    _register(other, "老人乙")
    t2 = _token(other)
    assert client.patch(f"/api/v1/reminders/{rid}", json={"status": "cancelled"}, headers=_h(t2)).status_code == 404


def test_chat_draft_then_confirm_writes_db():
    phone = _uniq()
    _register(phone, "老人丙")
    t = _token(phone)

    # 对话生成草案
    r = client.post(
        "/api/v1/chat",
        json={"text": "明天下午三点提醒我复诊"},
        headers=_h(t),
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["intent"] == "create_reminder"
    assert data["confirmation_required"] is True
    draft_id = data["data"]["draft_id"]

    # 确认前无提醒
    assert client.get("/api/v1/reminders", headers=_h(t)).json() == []

    # 确认 -> 写库
    c = client.post(f"/api/v1/reminders/confirm?draft_id={draft_id}", headers=_h(t))
    assert c.status_code == 200, c.text
    assert c.json()["title"] == "复诊"

    # 确认后有一条
    assert len(client.get("/api/v1/reminders", headers=_h(t)).json()) == 1

    # 重复确认草案 -> 409（防重复）
    assert client.post(f"/api/v1/reminders/confirm?draft_id={draft_id}", headers=_h(t)).status_code == 409


def test_memory_authorization_and_family_view():
    elder_phone, family_phone = _uniq(), _uniq()
    _register(elder_phone, "老人丁")
    _register(family_phone, "家属戊", role="family")
    te = _token(elder_phone)
    tf = _token(family_phone)

    # 老人写一条健康记忆
    m = client.post(
        "/api/v1/memories",
        json={"content": "对青霉素过敏", "category": "health"},
        headers=_h(te),
    )
    assert m.status_code == 201, m.text

    # 未授权时家属查看 -> 403
    assert client.get(f"/api/v1/family/elders/{elder_phone}/memories", headers=_h(tf)).status_code == 403

    # 老人授权 health 类别给家属
    g = client.post(
        "/api/v1/memories/grants",
        json={"family_phone": family_phone, "category": "health"},
        headers=_h(te),
    )
    assert g.status_code == 201, g.text

    # 授权后家属可看到
    view = client.get(f"/api/v1/family/elders/{elder_phone}/memories", headers=_h(tf))
    assert view.status_code == 200, view.text
    assert any(x["content"] == "对青霉素过敏" for x in view.json())

    # 撤销授权后 -> 403
    gid = g.json()["id"]
    assert client.delete(f"/api/v1/memories/grants/{gid}", headers=_h(te)).status_code == 204
    assert client.get(f"/api/v1/family/elders/{elder_phone}/memories", headers=_h(tf)).status_code == 403


def test_role_guard_family_cannot_create_grant():
    family_phone = _uniq()
    _register(family_phone, "家属己", role="family")
    tf = _token(family_phone)
    # 家属不能创建授权（仅老人）
    r = client.post(
        "/api/v1/memories/grants",
        json={"family_phone": family_phone, "category": "health"},
        headers=_h(tf),
    )
    assert r.status_code == 403
