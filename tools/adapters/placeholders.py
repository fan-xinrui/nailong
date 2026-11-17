"""Honest placeholders: no external service is claimed to be connected."""
from tools.base import ToolResult

def not_configured(service_name: str):
    def _run(arguments, context):
        return ToolResult("unsupported", f"{service_name} 尚未配置官方接口或设备端跳转，当前不会伪称已接通")
    return _run

def launch_request(app_name: str, uri: str | None):
    """Return a launch request for a client to handle; server does not launch device apps."""
    def _run(arguments, context):
        target = uri or arguments.get("uri")
        if not target:
            return ToolResult("failed", "缺少经过验证的应用深链接地址")
        return ToolResult("launched_only", f"已生成打开 {app_name} 的设备端跳转请求；尚未确认应用内操作完成",
                          {"launch_uri": target, "requires_client_launch": True})
    return _run
