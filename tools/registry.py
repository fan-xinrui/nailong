from __future__ import annotations
from tools.base import ToolSpec

class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"tool already registered: {spec.name}")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def describe(self) -> list[dict]:
        return [{"name": t.name, "description": t.description,
                 "invoke_mode": t.invoke_mode, "risk_level": t.risk_level,
                 "requires_confirmation": t.requires_confirmation,
                 "platforms": list(t.platforms), "auth_requirements": t.auth_requirements,
                 "availability": t.availability} for t in self._tools.values()]
