"""Deterministic first-pass router for external-service requests.

V3.6.1 narrows the old keyword rules. A single word such as "天气" in an
ordinary sentence ("今天天气真好") must not hijack the conversation into an
unavailable tool. A request is routed only when it contains both a service
domain and an explicit request/question marker.

The router never executes an unavailable integration as if it were connected.
"""
from __future__ import annotations

from typing import Any

from core.dispatcher import ToolDispatcher
from tools.bootstrap import build_registry

# Words that make a sentence an actual request rather than a statement.
_WEATHER_REQUEST_MARKERS = (
    "怎么样", "怎样", "如何", "查", "查一下", "查询", "看看", "看一下",
    "会不会", "下不下雨", "多少度", "气温", "冷不冷", "热不热", "预报",
    "带伞", "穿多少", "有没有雨",
)
_MAP_REQUEST_MARKERS = ("导航", "路线", "怎么去", "带我去", "地图", "怎么走")
_DOUBAO_ACTION_MARKERS = ("打开", "启动", "用豆包", "和豆包", "找豆包", "问问豆包")

_TOOL_LABELS = {
    "weather_lookup": "天气查询",
    "map_navigation": "地图导航",
    "doubao_app": "豆包 App",
    "calendar_create": "日历创建",
}

_TOOL_ALTERNATIVES = {
    "weather_lookup": "您可以用手机上的天气应用看一眼；如果要安排出门，我可以帮您记一条提醒。",
    "map_navigation": "您可以在手机地图里输入目的地查看路线；需要的话，我可以帮您记一条出门提醒。",
    "doubao_app": "请先在手机上打开豆包；我这边不能替您启动或操作其他应用。",
    "calendar_create": "您可以直接在手机日历里新建日程；需要的话，我可以帮您记一条本地提醒。",
}


def identify_external_tool(text: str) -> tuple[str, dict[str, Any]] | None:
    value = str(text or "").strip()
    if not value:
        return None

    # Task/memory/reminder requests keep priority over external tools.
    try:
        from logic import has_explicit_task_intent

        if has_explicit_task_intent(value):
            return None
    except Exception:
        pass

    if "豆包" in value and any(marker in value for marker in _DOUBAO_ACTION_MARKERS):
        return "doubao_app", {"text": value}

    if any(marker in value for marker in _MAP_REQUEST_MARKERS):
        return "map_navigation", {"text": value}

    weather_domain = any(word in value for word in ("天气", "气温", "下雨", "温度", "降雨"))
    if weather_domain and (
        any(marker in value for marker in _WEATHER_REQUEST_MARKERS)
        or value.rstrip("。！？!? ").endswith("天气")
    ):
        return "weather_lookup", {"text": value}

    return None


def _honest_message(tool_name: str, status: str, raw_message: str) -> str:
    label = _TOOL_LABELS.get(tool_name, tool_name)
    alternative = _TOOL_ALTERNATIVES.get(tool_name, "您可以换个方式处理，我不会把没有执行的操作说成已完成。")
    if status == "unsupported":
        return f"{label}目前还没有接通真实服务，我不能给您编造结果。{alternative}"
    if status == "failed":
        return f"{label}这次没有执行成功：{raw_message[:160]}。{alternative}"
    if status == "pending_user_action":
        return f"{label}需要您先确认后才会继续。{raw_message[:120]}"
    if status == "launched_only":
        return f"我已经生成了打开{label}的请求，但还没有确认应用内操作完成。{alternative}"
    return raw_message


def dispatch_external_request(text: str) -> dict[str, Any] | None:
    match = identify_external_tool(text)
    if not match:
        return None
    name, arguments = match
    dispatcher = ToolDispatcher(build_registry())
    result = dispatcher.dispatch(name, arguments, {"source": "elder_chat"})
    spec = dispatcher.registry.get(name)
    status = str(result.status)
    return {
        "tool": name,
        "status": status,
        "message": _honest_message(name, status, str(result.message)),
        "data": result.data,
        "executed": status == "success",
        "invoke_mode": spec.invoke_mode if spec else "unknown",
        "availability": spec.availability if spec else "unavailable",
    }
