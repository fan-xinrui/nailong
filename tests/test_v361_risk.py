"""V3.6.1 regression tests: local risk rules keep absolute priority."""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

import agent
from logic import analyze_text


def _risk(text: str) -> str:
    return analyze_text(text)["risk_level"]


def test_medical_emergency_is_r4_and_never_calls_llm(isolated_db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "unit-test-not-real")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")
    monkeypatch.setattr(
        agent,
        "_post_chat",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("R4 must not call LLM")),
    )
    result = agent.plan_request("救命，我摔倒了站不起来", "您", use_llm=True)
    assert result["risk"]["risk_level"] == "R4"
    assert result["llm_called"] is False
    assert result["candidate_reminder"] is None


def test_financial_fraud_is_r3_and_never_calls_llm(isolated_db, monkeypatch):
    monkeypatch.setattr(
        agent,
        "_post_chat",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("R3 must not call LLM")),
    )
    text = "我已经把银行卡密码告诉对方了，现在对方还在让我继续转钱。"
    result = agent.plan_request(text, "您", use_llm=True)
    assert result["risk"]["risk_level"] == "R3"
    assert result["llm_called"] is False
    assert "停止转账" in result["response"]
    assert result["candidate_reminder"] is None


def test_r2_suspicion_keeps_risk_reply_over_emotion(isolated_db):
    result = agent.plan_request("有个客服打电话给我，说要退款", "您", use_llm=True)
    assert result["risk"]["risk_level"] == "R2"
    assert result["intent"] != "emotional_support"
    assert result["candidate_reminder"] is None


def test_family_event_only_for_explicit_risk_levels():
    assert agent.build_family_event("今天心情不太好", analyze_text("今天心情不太好")) is None
    assert agent.build_family_event("明天有什么安排", analyze_text("明天有什么安排")) is None
    r2 = agent.build_family_event("有个客服打电话给我", analyze_text("有个客服打电话给我"))
    assert r2 is not None and r2["risk_level"] == "R2"
    r3 = agent.build_family_event(
        "账户涉嫌违法，请马上把钱转到指定账户",
        analyze_text("账户涉嫌违法，请马上把钱转到指定账户"),
        family_authorized=True,
    )
    assert r3["status"] == "已模拟通知家属"


def test_risk_levels_are_deterministic():
    assert _risk("救命，我喘不上气") == "R4"
    assert _risk("账户涉嫌违法，马上转账") == "R3"
    assert _risk("有个客服打电话给我") == "R2"
    assert _risk("今天天气真好") == "R1"
