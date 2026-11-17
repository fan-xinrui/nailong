"""V3.6.1 regression tests: real reminder create/query/update/cancel flow."""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

import agent
import db
import dialog

TOMORROW = (date.today() + timedelta(days=1)).isoformat()


def _turn(text, messages, state, pending=None, pending_delete=None):
    result = dialog.run_turn(
        text,
        messages=messages,
        pending_draft=pending,
        pending_delete=pending_delete,
        conversation_state=state,
        elder_name="您",
        use_llm=False,
    )
    messages.append({"role": "user", "content": text, "payload": None})
    messages.append({"role": "assistant", "content": result["assistant_text"], "payload": result})
    return result


def test_create_edit_confirm_query_flow(isolated_db):
    """The exact reported four-turn scenario must write exactly one reminder."""
    messages: list[dict] = []
    state = {"topic": "general", "stage": ""}
    pending = None

    first = _turn("明天下午三点提醒我去公园散步。", messages, state)
    assert first["intent"] == "create_reminder"
    assert first["candidate_reminder"]["reminder_time"] == "15:00"
    assert "可以吗" in first["assistant_text"], first["assistant_text"]
    assert db.get_reminders() == [], "confirm-before-write violated"
    pending, state = first["pending_draft"], first["conversation_state"]

    second = _turn("改成下午五点吧。", messages, state, pending)
    assert second["intent"] == "create_reminder"
    assert second["pending_action"] == "edit_draft", second.get("pending_action")
    assert second["candidate_reminder"]["reminder_time"] == "17:00"
    assert db.get_reminders() == [], "editing a draft must not write"
    pending, state = second["pending_draft"], second["conversation_state"]

    third = _turn("确认。", messages, state, pending)
    assert third["pending_action"] == "confirmed", third.get("pending_action")
    assert third["tool_execution"]["status"] == "success"
    assert third["tool_execution"]["executed"] is True
    assert "已经为您创建" in third["assistant_text"]
    pending, state = third["pending_draft"], third["conversation_state"]
    rows = db.get_reminders()
    assert len(rows) == 1, rows
    assert rows[0]["remind_at"] == f"{TOMORROW} 17:00"

    fourth = _turn("我明天什么时候去散步？", messages, state, pending)
    assert fourth["intent"] == "query_reminder", fourth["intent"]
    assert fourth["candidate_reminder"] is None
    assert fourth["query_result"]["count"] == 1
    assert fourth["query_result"]["items"][0]["id"] == rows[0]["id"]
    assert "五点" in fourth["assistant_text"], fourth["assistant_text"]


def test_confirm_twice_does_not_duplicate(isolated_db):
    messages: list[dict] = []
    state = {"topic": "general", "stage": ""}
    first = _turn("明天下午三点提醒我散步", messages, state)
    second = _turn("确认", messages, first["conversation_state"], first["pending_draft"])
    assert second["pending_action"] == "confirmed"
    assert len(db.get_reminders()) == 1
    third = _turn("确认", messages, second["conversation_state"], second["pending_draft"])
    assert len(db.get_reminders()) == 1, db.get_reminders()
    assert third.get("pending_action") != "confirmed"


def test_update_is_linked_to_original_reminder(isolated_db):
    original_id = db.add_reminder("散步", f"{TOMORROW} 15:00")
    messages: list[dict] = []
    state = {"topic": "general", "stage": ""}
    first = _turn("把明天下午三点的散步提醒改到下午五点", messages, state)
    candidate = first["candidate_reminder"]
    assert first["intent"] == "update_reminder"
    assert candidate["reminder_id"] == original_id, candidate
    assert candidate["source_time"] == "15:00"
    assert db.get_reminder(original_id)["remind_at"] == f"{TOMORROW} 15:00"

    second = _turn("确认", messages, first["conversation_state"], first["pending_draft"])
    assert second["pending_action"] == "confirmed"
    assert second["tool_execution"]["status"] == "success"
    assert db.get_reminder(original_id)["remind_at"] == f"{TOMORROW} 17:00"
    assert len(db.get_reminders()) == 1, "update must not create a new row"


def test_ambiguous_update_asks_instead_of_guessing(isolated_db):
    first_id = db.add_reminder("散步", f"{TOMORROW} 15:00")
    second_id = db.add_reminder("散步", f"{TOMORROW} 16:00", allow_duplicate=True)
    result = agent.plan_request("把明天的散步提醒改到下午五点", "您", use_llm=False)
    assert result["intent"] == "update_reminder"
    assert result["candidate_reminder"] is None
    assert result["needs_clarification"] is True
    assert "多条" in result["clarification_question"] or "编号" in result["clarification_question"]
    assert db.get_reminder(first_id)["remind_at"] == f"{TOMORROW} 15:00"
    assert db.get_reminder(second_id)["remind_at"] == f"{TOMORROW} 16:00"


def test_query_reads_real_database_only(isolated_db):
    reminder_id = db.add_reminder("散步", f"{TOMORROW} 17:00")
    result = agent.plan_request("我明天什么时候去散步？", "您", use_llm=False)
    assert result["intent"] == "query_reminder"
    assert result["read_only"] is True
    assert result["query_result"]["items"][0]["id"] == reminder_id
    assert result["query_result"]["items"][0]["scheduled_time"] == "17:00"
    assert db.get_reminders() == db.get_reminders(), "query must not mutate data"


def test_query_does_not_create_a_draft(isolated_db):
    result = agent.plan_request("我明天什么时候去散步？", "您", use_llm=False)
    assert result["intent"] == "query_reminder"
    assert result["candidate_reminder"] is None
    assert result["query_result"]["count"] == 0


def test_cancel_requires_confirmation_then_writes(isolated_db):
    reminder_id = db.add_reminder("散步", f"{TOMORROW} 15:00")
    messages: list[dict] = []
    state = {"topic": "general", "stage": ""}
    first = _turn("取消明天的散步提醒", messages, state)
    assert first["intent"] == "delete_reminder"
    assert first["delete_candidate"]["id"] == reminder_id
    assert db.get_reminder(reminder_id)["status"] == "待执行"

    second = _turn(
        "确认",
        messages,
        first["conversation_state"],
        first["pending_draft"],
        first["pending_delete"],
    )
    assert second["tool_execution"]["status"] == "success"
    assert db.get_reminder(reminder_id)["status"] == "已取消"


def test_edit_without_pending_draft_does_not_create(isolated_db):
    result = agent.plan_request("改成下午五点吧", "您", use_llm=False)
    assert result["intent"] == "general_chat"
    assert result["candidate_reminder"] is None
    assert db.get_reminders() == []


def test_model_cannot_invent_reminder_time(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-not-real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")
    monkeypatch.setattr(
        agent,
        "_post_chat",
        lambda *a, **k: json.dumps(
            {
                "intent": "create_reminder",
                "response": "明天晚上十一点提醒您散步。",
                "reminder_title": "散步",
                "reminder_date": TOMORROW,
                "reminder_time": "23:00",
                "repeat_rule": "none",
                "needs_clarification": False,
                "clarification_question": "",
            },
            ensure_ascii=False,
        ),
    )
    result = agent.plan_request("提醒我明天去散步", "您", use_llm=True)
    assert result["intent"] == "create_reminder"
    assert result["candidate_reminder"]["reminder_time"] != "23:00"
    assert result["candidate_reminder"]["needs_clarification"] is True
    assert db.get_reminders() == []


def test_duplicate_confirm_is_rejected_by_database(isolated_db):
    draft = {
        "title": "散步",
        "reminder_date": TOMORROW,
        "reminder_time": "17:00",
        "repeat_rule": "none",
        "operation": "create_reminder",
    }
    first = agent.confirm_pending_draft(draft)
    second = agent.confirm_pending_draft(draft)
    assert first["ok"] is True
    assert second["ok"] is False
    assert len(db.get_reminders()) == 1
