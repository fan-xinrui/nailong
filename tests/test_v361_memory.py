"""V3.6.1 regression tests: long-term memory stays explicit and separate."""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

import db
import dialog


def test_memory_add_then_query_uses_database(isolated_db):
    messages: list[dict] = []
    state = {"topic": "general", "stage": ""}
    added = dialog.run_turn(
        "记住我每天早上喜欢喝一杯温水",
        messages=messages,
        conversation_state=state,
        elder_name="您",
        use_llm=False,
    )
    assert added["intent"] == "add_memory", added["intent"]
    assert added["memory_saved"] is not None
    assert len(db.get_memories()) == 1
    assert db.get_reminders() == [], "memory add must not create a reminder"

    messages.append({"role": "user", "content": "记住我每天早上喜欢喝一杯温水", "payload": None})
    messages.append({"role": "assistant", "content": added["assistant_text"], "payload": added})
    queried = dialog.run_turn(
        "我之前说过什么习惯？",
        messages=messages,
        conversation_state=added["conversation_state"],
        elder_name="您",
        use_llm=False,
    )
    assert queried["intent"] == "query_memory", queried["intent"]
    assert "温水" in queried["assistant_text"]
    assert db.get_reminders() == []


def test_ordinary_chat_and_emotion_do_not_write_memory(isolated_db):
    dialog.run_turn("今天天气真好", messages=[], elder_name="您", use_llm=False)
    dialog.run_turn("我一个人在家，心里有点闷", messages=[], elder_name="您", use_llm=False)
    assert db.get_memories() == []
    assert db.get_reminders() == []
