from core.dispatcher import ToolDispatcher
from tools.base import ToolResult, ToolSpec
from tools.registry import ToolRegistry

def test_confirmation_gate():
    registry = ToolRegistry()
    registry.register(ToolSpec("write", "write", "local", lambda a,c: ToolResult("success", "ok"), requires_confirmation=True))
    dispatcher = ToolDispatcher(registry)
    assert dispatcher.dispatch("write").status == "pending_user_action"
    assert dispatcher.dispatch("write", confirmed=True).status == "success"

def test_unknown_tool_is_not_executed():
    assert ToolDispatcher(ToolRegistry()).dispatch("not_registered").status == "unsupported"

def test_registry_rejects_duplicate_names():
    registry = ToolRegistry()
    spec = ToolSpec("x", "x", "local", lambda a,c: ToolResult("success", "ok"))
    registry.register(spec)
    try:
        registry.register(spec)
        assert False, "duplicate should fail"
    except ValueError:
        pass
