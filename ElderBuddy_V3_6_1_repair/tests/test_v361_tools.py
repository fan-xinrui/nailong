"""V3.6.1 regression tests: honest tool routing and execution feedback."""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

import dialog
from core.dispatcher import ToolDispatcher
from core.request_router import dispatch_external_request, identify_external_tool
from tools.base import ToolResult, ToolSpec
from tools.bootstrap import build_registry
from tools.registry import ToolRegistry


def test_ordinary_sentence_with_weather_word_is_not_routed():
    assert identify_external_tool("今天天气真好") is None
    assert identify_external_tool("我今天心情不太好") is None
    assert identify_external_tool("我想聊聊天") is None
    assert identify_external_tool("明天早上提醒我散步") is None


def test_clear_weather_request_is_routed_but_unavailable():
    assert identify_external_tool("帮我看看明天天气") == (
        "weather_lookup",
        {"text": "帮我看看明天天气"},
    )
    result = dispatch_external_request("帮我看看明天天气")
    assert result["status"] == "unsupported"
    assert result["availability"] == "unavailable"
    assert result["executed"] is False
    assert "没有接通" in result["message"]
    assert "已经完成" not in result["message"]
    assert "已为您查询" not in result["message"]


def test_map_request_is_honestly_unavailable():
    result = dispatch_external_request("帮我导航到医院")
    assert result["tool"] == "map_navigation"
    assert result["status"] == "unsupported"
    assert result["executed"] is False
    assert "地图" in result["message"]


def test_doubao_request_is_honestly_unavailable():
    result = dispatch_external_request("我想打开豆包和它聊聊天")
    assert result["tool"] == "doubao_app"
    assert result["status"] == "unsupported"
    assert result["executed"] is False
    assert "不能" in result["message"]


def test_external_tools_are_not_marked_tested():
    registry = build_registry()
    for name in ("weather_lookup", "map_navigation", "doubao_app", "calendar_create"):
        spec = registry.get(name)
        assert spec is not None
        assert spec.availability == "unavailable", (name, spec.availability)
        assert spec.availability != "tested"
    for name in ("search_memories", "query_reminders", "create_reminder"):
        assert registry.get(name).availability == "tested"


def test_launched_only_is_not_reported_as_completed():
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            "fake_launcher",
            "fake",
            "deep_link",
            lambda arguments, context: ToolResult("launched_only", "已生成打开请求"),
            availability="configured",
        )
    )
    result = ToolDispatcher(registry).dispatch("fake_launcher")
    assert result.status == "launched_only"
    assert "已生成打开请求" in result.message
    assert "已经完成" not in result.message


def test_unknown_tool_returns_unsupported():
    assert ToolDispatcher(ToolRegistry()).dispatch("not_registered").status == "unsupported"


def test_tool_state_and_final_reply_are_consistent(isolated_db):
    result = dialog.run_turn("帮我导航到医院", messages=[], elder_name="您", use_llm=False)
    execution = result["tool_execution"]
    assert execution["status"] == "unsupported"
    assert execution["executed"] is False
    assert "地图" in result["assistant_text"]
    assert "已经为您导航" not in result["assistant_text"]
    assert "已经完成" not in result["assistant_text"]
