from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable

@dataclass(frozen=True)
class ToolResult:
    status: str  # success | failed | pending_user_action | launched_only | unsupported
    message: str
    data: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        allowed = {"success", "failed", "pending_user_action", "launched_only", "unsupported"}
        if self.status not in allowed:
            raise ValueError(f"unsupported tool status: {self.status}")

@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    invoke_mode: str  # local | api | mcp | deep_link | manual
    handler: Callable[[dict[str, Any], dict[str, Any]], ToolResult]
    risk_level: str = "low"
    requires_confirmation: bool = False
    platforms: tuple[str, ...] = ()
    auth_requirements: str = "none"
    availability: str = "tested"  # planned | configured | connected | tested | unavailable

    def __post_init__(self):
        if self.invoke_mode not in {"local", "api", "mcp", "deep_link", "manual"}:
            raise ValueError(f"unsupported invoke_mode: {self.invoke_mode}")
        if self.availability not in {"planned", "configured", "connected", "tested", "unavailable"}:
            raise ValueError(f"unsupported availability: {self.availability}")
