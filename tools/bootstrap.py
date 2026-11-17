from tools.base import ToolSpec
from tools.registry import ToolRegistry
from tools.adapters.legacy_local import LegacyLocalAdapter
from tools.adapters.placeholders import not_configured

LEGACY = {
    "search_memories": ("检索长期记忆", False),
    "list_reminders": ("列出本地提醒", False),
    "query_reminders": ("查询本地提醒", False),
    "analyze_fraud": ("本地反诈规则分析", False),
    "create_reminder": ("创建本地提醒", True),
    "update_reminder": ("修改本地提醒", True),
    "update_reminder_status": ("更新本地提醒状态", True),
    "add_memory": ("写入长期记忆", True),
}

def build_registry() -> ToolRegistry:
    registry = ToolRegistry()
    for name, (description, confirm) in LEGACY.items():
        registry.register(ToolSpec(name, description, "local", LegacyLocalAdapter(name),
            requires_confirmation=confirm, availability="tested"))
    # These entries are intentionally marked unavailable until real credentials,
    # official interfaces, and end-to-end tests exist.
    for name, description in {
        "weather_lookup": "天气查询（待接入真实 API）",
        "calendar_create": "日历创建（待核实服务商接口）",
        "map_navigation": "地图导航（待设备端跳转验证）",
        "doubao_app": "豆包 App（待设备端深链接验证）",
    }.items():
        registry.register(ToolSpec(name, description, "api" if name == "weather_lookup" else "deep_link",
            not_configured(description), availability="unavailable"))
    return registry
