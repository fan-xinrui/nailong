"""Uniform, honest tool dispatch.

V3.6.1 validates the execution status returned by every adapter. A tool that
was never connected is reported as ``unsupported``; confidence is never
inflated to make a conversation look successful.
"""
from __future__ import annotations

from typing import Any

from tools.base import ToolResult
from tools.registry import ToolRegistry

VALID_STATUSES = {"success", "failed", "pending_user_action", "launched_only", "unsupported"}


class ToolDispatcher:
    def __init__(self, registry: ToolRegistry):
        self.registry = registry

    def dispatch(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
        *,
        confirmed: bool = False,
    ) -> ToolResult:
        spec = self.registry.get(name)
        if spec is None:
            return ToolResult("unsupported", f"没有注册名为 {name} 的工具")
        if spec.availability in {"planned", "unavailable"}:
            return ToolResult("unsupported", f"工具 {name} 当前没有接通，不能执行")
        if spec.requires_confirmation and not confirmed:
            return ToolResult("pending_user_action", "该操作需要先获得用户明确确认", {"tool": name})
        try:
            call_context = dict(context or {})
            call_context["confirmed"] = bool(confirmed)
            result = spec.handler(arguments or {}, call_context)
            if not isinstance(result, ToolResult):
                return ToolResult("failed", "工具返回格式不符合统一接口")
            if result.status not in VALID_STATUSES:
                return ToolResult("failed", f"工具返回了未定义的状态：{result.status}")
            return result
        except PermissionError as exc:
            return ToolResult("pending_user_action", str(exc), {"tool": name})
        except Exception as exc:
            return ToolResult("failed", f"工具执行失败：{type(exc).__name__}: {exc}")
