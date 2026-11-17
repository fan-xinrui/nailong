"""Bridge existing V3.5.1 local tools into the V3.6 registry."""
from __future__ import annotations
from typing import Any
from tools.base import ToolResult

class LegacyLocalAdapter:
    def __init__(self, tool_name: str):
        self.tool_name = tool_name

    def __call__(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        # Lazy import avoids a circular dependency during app startup.
        import agent
        raw = agent.execute_tool(self.tool_name, arguments,
            confirmed=bool(context.get("confirmed", False)),
            allow_duplicate=bool(context.get("allow_duplicate", False)))
        return ToolResult("success", str(raw.get("message", "本地工具执行完成")), raw)
