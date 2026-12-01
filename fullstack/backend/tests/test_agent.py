"""Agent 层测试：LLM 结构化输出解析 + 本地降级 + 端到端意图。"""
import json

from elderbuddy_api import agent
from elderbuddy_api.agent import (
    AgentDecision,
    extract_title,
    llm_enabled,
    local_decide,
    resolve_time,
)


def test_local_decide_intents():
    assert local_decide("确认").intent == "confirm"
    d = local_decide("明天下午三点提醒我买药")
    assert d.intent == "create_reminder"
    assert d.title == "买药"
    assert "15:00" in d.remind_at
    assert d.needs_confirmation is True
    assert local_decide("我好难过").intent == "emotion_support"
    assert local_decide("今天天气怎么样").intent == "chat"


def test_time_and_title_parsing():
    assert "15:00" in resolve_time("明天下午三点提醒我买药").strftime("%H:%M")
    assert extract_title("记得后天上午九点去医院") == "去医院"


def test_llm_decision_parsing(monkeypatch):
    """模拟 OpenAI 兼容接口返回，验证能解析成结构化决策。"""
    payload = {
        "intent": "create_reminder",
        "reply": "好的，您想让我提醒您买药，对吗？回复“确认”就可以。",
        "title": "买药",
        "remind_at": "2026-12-02T15:00:00",
        "needs_confirmation": True,
    }

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"
                    }
                }]
            }

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, *a, **kw):
            return FakeResponse()

    monkeypatch.setattr(agent.httpx, "Client", FakeClient)
    monkeypatch.setattr(agent.settings, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(agent.settings, "LLM_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setattr(agent.settings, "LLM_MODEL", "test-model")

    assert llm_enabled() is True
    d = agent.llm_decide("明天下午三点提醒我买药")
    assert d.intent == "create_reminder"
    assert d.title == "买药"
    assert d.remind_at == "2026-12-02T15:00:00"
    assert d.engine == "llm"
    assert d.needs_confirmation is True


def test_decide_degrades_when_llm_fails(monkeypatch):
    """大模型调用失败时必须自动降级，保证服务不中断。"""
    monkeypatch.setattr(agent.settings, "LLM_API_KEY", "bad-key")
    monkeypatch.setattr(agent.settings, "LLM_BASE_URL", "https://127.0.0.1:9/v1")
    monkeypatch.setattr(agent.settings, "LLM_MODEL", "x")
    monkeypatch.setattr(agent.settings, "AGENT_MODE", "auto")
    d = agent.decide("明天下午三点提醒我买药")
    assert d.engine == "local"
    assert d.intent == "create_reminder"
