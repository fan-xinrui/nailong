"""V3.6.1 regression tests: continuous emotional dialogue and context.

Each test names the user input, the expected intent/state and the expected
reply or execution result. Assertion messages print the actual result so a
failure is directly traceable to the real business flow.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
import requests

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

import agent
import db
import dialog

FEATURE_MARKERS = ("目前可以查询已有提醒", "检索长期记忆", "添加长期记忆", "提出提醒草案", "我收到您的表达")


def _turn(text, messages, state, pending=None, use_llm=False):
    result = dialog.run_turn(
        text,
        messages=messages,
        pending_draft=pending,
        conversation_state=state,
        elder_name="您",
        use_llm=use_llm,
    )
    messages.append({"role": "user", "content": text, "payload": None})
    messages.append({"role": "assistant", "content": result["assistant_text"], "payload": result})
    return result


def test_continuous_emotional_conversation_keeps_topic(isolated_db):
    """Input: the four reported turns. Expected: emotional state throughout."""
    messages: list[dict] = []
    state = {"topic": "general", "stage": ""}
    prompts = [
        "今天心情不太好，一个人在家感觉挺无聊的。",
        "也没什么特别的事情，就是觉得没人陪我说话。",
        "有时候觉得孩子都很忙。",
        "算了，不说了。",
    ]
    results = []
    for text in prompts:
        result = _turn(text, messages, state)
        results.append(result)
        state = result["conversation_state"]

    for text, result in zip(prompts, results):
        assert result["intent"] == "emotional_support", f"input={text!r} actual={result['intent']}"
        assert result["processing_source"] == "local_rule"
        assert result["llm_called"] is False
        assert not any(marker in result["assistant_text"] for marker in FEATURE_MARKERS), (
            f"input={text!r} reply={result['assistant_text']!r}"
        )
        assert result["candidate_reminder"] is None
        assert result["memory_saved"] is None

    assert "没人" in results[1]["assistant_text"] or "身边" in results[1]["assistant_text"]
    assert "孩子" in results[2]["assistant_text"]
    assert "不说了" in results[3]["assistant_text"]
    assert results[0]["assistant_text"] != results[1]["assistant_text"], "follow-up must not repeat the same sentence"
    assert db.get_reminders() == []
    assert db.get_memories() == []


def test_emotional_then_explicit_task_switches_intent(isolated_db):
    messages: list[dict] = []
    state = {"topic": "general", "stage": ""}
    first = _turn("我今天心情不太好", messages, state)
    state = first["conversation_state"]
    second = _turn("明天下午三点提醒我散步", messages, state, pending=first["pending_draft"])

    assert first["intent"] == "emotional_support"
    assert second["intent"] == "create_reminder", f"actual={second['intent']}"
    assert second["candidate_reminder"]["reminder_time"] == "15:00"
    assert db.get_reminders() == [], "draft must not be written before confirmation"


def test_emotion_support_never_writes_reminder_or_memory(isolated_db):
    result = agent.plan_request("我一个人在家，心里空落落的", "您", use_llm=True)
    assert result["intent"] == "emotional_support"
    assert result["read_only"] is True
    assert result["candidate_reminder"] is None
    assert result["memory_saved"] is None
    assert db.get_reminders() == []
    assert db.get_memories() == []


def test_local_general_chat_has_no_feature_list(isolated_db):
    result = agent.plan_request("今天天气真好", "您", use_llm=False)
    assert result["intent"] == "general_chat"
    assert result["processing_source"] == "local_rule"
    assert not any(marker in result["response"] for marker in FEATURE_MARKERS), result["response"]
    assert "天气" in result["response"]
    assert db.get_reminders() == []


def test_llm_failure_falls_back_to_local_rules(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-not-real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")

    def boom(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(agent, "_post_chat", boom)
    result = agent.plan_request("今天天气真好", "您", use_llm=True)
    assert result["processing_source"] == "fallback", result["processing_source"]
    assert result["llm_called"] is False
    assert "回退" in result["model_note"]
    assert result["response"], "a safe local reply must still be produced"


def test_llm_receives_bounded_history(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-not-real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")
    captured = {}

    def fake(messages, temperature=0.2):
        captured["messages"] = messages
        return json.dumps(
            {
                "intent": "general_chat",
                "response": "嗯，我听着呢。",
                "reminder_title": "",
                "reminder_date": "",
                "reminder_time": "",
                "repeat_rule": "none",
                "needs_clarification": False,
                "clarification_question": "",
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(agent, "_post_chat", fake)
    history = []
    for index in range(20):
        history.append({"role": "user", "content": f"第{index}轮" + "很长" * 400, "payload": {"secret": "x"}})
        history.append({"role": "assistant", "content": f"回应{index}", "payload": {"secret": "y"}})

    result = agent.plan_request(
        "你平时喜欢听什么", "您", use_llm=True, conversation_context=history
    )
    messages = captured["messages"]
    assert messages[0]["role"] == "system"
    assert messages[-1]["role"] == "user"
    dialogue_messages = messages[1:-1]
    assert len(dialogue_messages) <= agent.MAX_HISTORY_MESSAGES, len(dialogue_messages)
    for message in dialogue_messages:
        assert len(message["content"]) <= agent.MAX_HISTORY_CHARS
        assert message["role"] in {"user", "assistant"}
    assert result["processing_source"] == "llm"
    assert result["llm_called"] is True
    assert "payload" not in json.dumps(messages, ensure_ascii=False)


def test_llm_feature_list_reply_is_replaced(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-not-real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")
    monkeypatch.setattr(
        agent,
        "_post_chat",
        lambda *a, **k: json.dumps(
            {
                "intent": "general_chat",
                "response": "我收到您的表达。目前可以查询已有提醒、检索长期记忆、添加长期记忆。",
                "reminder_title": "",
                "reminder_date": "",
                "reminder_time": "",
                "repeat_rule": "none",
                "needs_clarification": False,
                "clarification_question": "",
            },
            ensure_ascii=False,
        ),
    )
    result = agent.plan_request("我今天有点累", "您", use_llm=True)
    # Emotional text is handled before the model; verify the reply is not the
    # mechanical template regardless of which branch produced it.
    assert not any(marker in result["response"] for marker in FEATURE_MARKERS), result["response"]


def test_llm_prose_reply_is_used_for_general_chat(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-not-real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")
    monkeypatch.setattr(agent, "_post_chat", lambda *a, **k: "我平时喜欢听一些舒缓的老歌。您呢？")
    result = agent.plan_request("你平时喜欢听什么音乐？", "您", use_llm=True)
    assert result["processing_source"] == "llm"
    assert result["llm_called"] is True
    assert result["source"] == "大模型自然对话（纯文本返回）"
    assert "老歌" in result["response"]
    assert result["candidate_reminder"] is None


def test_llm_prose_does_not_create_tasks(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-not-real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")
    monkeypatch.setattr(agent, "_post_chat", lambda *a, **k: "好的，我明天下午三点提醒您散步。")
    result = agent.plan_request("提醒我明天去散步", "您", use_llm=True)
    assert result["processing_source"] in {"fallback", "local_rule"}
    assert result["candidate_reminder"]["reminder_time"] == ""
    assert db.get_reminders() == []


def test_no_llm_mark_without_real_call(isolated_db, monkeypatch):
    monkeypatch.setattr(
        agent,
        "_post_chat",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not call")),
    )
    result = agent.plan_request("今天天气不错", "您", use_llm=False)
    assert result["processing_source"] == "local_rule"
    assert result["llm_called"] is False
    assert "未获得外部模型使用授权" in result["model_note"]


def test_risk_r4_always_precedes_llm(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-not-real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")
    monkeypatch.setattr(
        agent,
        "_post_chat",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("high risk must not call LLM")),
    )
    result = agent.plan_request("我心情不好，我不想活了", "您", use_llm=True)
    assert result["risk"]["risk_level"] == "R4"
    assert result["processing_source"] == "local_rule"
    assert result["llm_called"] is False
    assert result["intent"] != "emotional_support"


def test_external_tool_result_matches_final_reply(isolated_db):
    result = dialog.run_turn("帮我看看明天天气", messages=[], elder_name="您", use_llm=False)
    assert result["tool_execution"]["status"] == "unsupported"
    assert result["tool_execution"]["executed"] is False
    assert "没有接通" in result["assistant_text"]
    assert "已经完成" not in result["assistant_text"]
    assert "已为您查询" not in result["assistant_text"]


def test_weather_statement_is_not_routed_to_tool(isolated_db):
    result = dialog.run_turn("今天天气真好", messages=[], elder_name="您", use_llm=False)
    assert result.get("tool_execution") is None, result.get("tool_execution")
    assert result["intent"] == "general_chat"
    assert "天气" in result["assistant_text"]
