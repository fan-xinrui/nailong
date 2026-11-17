from pathlib import Path
import sys
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from core.request_router import identify_external_tool, dispatch_external_request


def test_weather_request_routes_to_weather_tool():
    assert identify_external_tool("帮我看看明天天气") == ("weather_lookup", {"text": "帮我看看明天天气"})


def test_map_request_routes_to_map_tool():
    assert identify_external_tool("帮我导航到医院") == ("map_navigation", {"text": "帮我导航到医院"})


def test_doubao_request_routes_to_app_tool():
    assert identify_external_tool("我想打开豆包和它聊聊天") == ("doubao_app", {"text": "我想打开豆包和它聊聊天"})


def test_ordinary_chat_is_not_routed():
    assert identify_external_tool("我今天心情不太好") is None
    assert identify_external_tool("明天早上提醒我散步") is None


def test_external_tools_are_honestly_unavailable_until_configured():
    for text in ("帮我看看明天天气", "帮我导航到医院", "打开豆包"):
        result = dispatch_external_request(text)
        assert result is not None
        assert result["status"] == "unsupported"
        assert result["availability"] == "unavailable"
