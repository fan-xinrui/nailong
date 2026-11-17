"""V3.6.1 regression tests: LLM authorization persistence and privacy."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

import agent
import db


def _all_values(path: Path) -> str:
    conn = sqlite3.connect(path)
    try:
        tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        chunks = []
        for table in tables:
            for row in conn.execute(f"SELECT * FROM {table}"):
                chunks.append(" ".join(str(value) for value in row))
    finally:
        conn.close()
    return "\n".join(chunks)


def test_settings_table_is_added_without_touching_existing_data(isolated_db):
    db.add_memory("称呼偏好", "希望系统称呼我李爷爷", "交互偏好")
    reminder_id = db.add_reminder("散步", "2026-11-17 09:00")
    event_id = db.add_event(
        input_text="有个客服打电话给我",
        risk_level="R2",
        category="存在可疑风险线索",
        evidence="客服",
        advice="请核实",
        action="仅向老人提示",
        status="已向老人提示",
    )
    db.set_bool_setting("use_llm", True)
    db.init_db()  # re-running the additive migration must preserve everything
    assert db.get_bool_setting("use_llm", False) is True
    assert db.get_reminder(reminder_id)["title"] == "散步"
    assert db.get_events(limit=10)[0]["id"] == event_id
    assert any(memory["value"] == "希望系统称呼我李爷爷" for memory in db.get_memories())


def test_model_switch_defaults_to_off(isolated_db):
    assert db.get_bool_setting("use_llm", False) is False


def test_model_switch_round_trips_true_and_false(isolated_db):
    db.set_bool_setting("use_llm", True)
    assert db.get_bool_setting("use_llm", False) is True
    db.set_bool_setting("use_llm", False)
    assert db.get_bool_setting("use_llm", False) is False
    # A new connection / simulated app restart reads the persisted value.
    assert db.get_setting("use_llm") == "0"


def test_api_key_cannot_be_persisted(isolated_db):
    with pytest.raises(ValueError):
        db.set_setting("LLM_API_KEY", "unit-test-secret-should-not-be-stored")
    assert "unit-test-secret-should-not-be-stored" not in _all_values(isolated_db)


def test_llm_config_does_not_write_key_to_database(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-secret-should-not-be-stored")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("LLM_MODEL", "deepseek-flash")
    config = agent.get_llm_config()
    assert config["configured"] is True
    assert config["model"] == "deepseek-flash"
    assert "unit-test-secret-should-not-be-stored" not in _all_values(isolated_db)


def test_llm_config_timeout_is_bounded(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "x")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("LLM_MODEL", "deepseek-flash")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "9999")
    assert agent.get_llm_config()["timeout"] == 90
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "not-a-number")
    assert agent.get_llm_config()["timeout"] == 30


def test_env_example_contains_no_real_key():
    content = (PROJECT / ".env.example").read_text(encoding="utf-8")
    assert "LLM_API_KEY=\n" in content
    assert "sk-" not in content


def test_authorization_off_keeps_input_local(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-not-real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")
    called = {"value": False}

    def fake(*args, **kwargs):
        called["value"] = True
        raise AssertionError("authorization is off; model must not be called")

    monkeypatch.setattr(agent, "_post_chat", fake)
    result = agent.plan_request("今天心里有点闷", "您", use_llm=False)
    assert called["value"] is False
    assert result["llm_called"] is False
    assert result["processing_source"] == "local_rule"
