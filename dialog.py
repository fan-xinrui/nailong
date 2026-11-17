"""Streamlit-independent dialogue pipeline for V3.6.1.

Keeping the turn pipeline here makes the real business flow testable without a
browser: reminder-draft follow-ups, text confirmation, tool routing and the
final elder-facing reply all run through the same functions used by the UI.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import agent
import db
from agent import SOURCE_TOOL
from core.request_router import dispatch_external_request


def _short_risk_text(level: str) -> str:
    if level == "R4":
        return "请先确保自己的安全，我陪您一起处理。"
    if level == "R3":
        return "您先别急，这件事风险很高，请先停下来。"
    if level == "R2":
        return "这条信息里有需要核实的地方，您先别着急。"
    return ""


def _date_label(value: str) -> str:
    try:
        target = date.fromisoformat(str(value))
    except (ValueError, TypeError):
        return str(value or "")
    relative = {0: "今天", 1: "明天", 2: "后天", 3: "大后天"}.get((target - date.today()).days)
    return relative or target.isoformat()


def assistant_text(result: dict[str, Any]) -> str:
    """Natural-language reply for elders; never exposes internal intent names."""
    risk = result.get("risk", {})
    level = str(risk.get("risk_level", "R1"))
    if level in {"R2", "R3", "R4"}:
        return _short_risk_text(level)

    intent = result.get("intent")
    candidate = result.get("candidate_reminder")
    query = result.get("query_result")

    if result.get("tool_execution"):
        return str(result.get("response") or result["tool_execution"].get("message") or "")
    if intent == "query_reminder":
        items = (query or {}).get("items") or []
        if len(items) == 1:
            item = items[0]
            when = agent._spoken_datetime(item.get("occur_date", ""), item.get("scheduled_time", ""))
            return f"{when}，您有“{item.get('title', '')}”这条提醒。"
        if items:
            return str((query or {}).get("summary") or "我帮您看了一下，找到这些安排：")
        return str((query or {}).get("summary") or "暂时没有找到安排。")
    if intent == "create_reminder" and candidate:
        if candidate.get("needs_clarification"):
            return str(result.get("response") or "请您核对提醒的日期和时间。")
        return str(result.get("response") or "我整理了一条提醒，请您核对下面的内容。")
    if intent == "update_reminder" and candidate:
        if candidate.get("needs_clarification"):
            return str(result.get("response") or "请您核对修改后的日期和时间。")
        return str(result.get("response") or "我整理了修改内容，请您核对。")
    if intent == "delete_reminder" and result.get("delete_candidate"):
        target = result["delete_candidate"]
        return (
            f"我找到了“{target.get('title', '')}”这条提醒（{target.get('remind_at', '')}）。"
            "取消只会把状态改成已取消，请您核对下面这一条。"
        )
    if intent == "add_memory":
        return str(result.get("response") or "这条信息已经保存到长期记忆。")
    if intent == "query_memory":
        return str(result.get("response") or "我暂时没有找到相关的长期记忆。")
    if intent == "contact_family":
        return str(result.get("response") or "目前只能查看已保存的联系人设置。")
    return str(result.get("response") or "我在这里，您可以慢慢说。")


def _attach_tool_result(result: dict[str, Any], text: str) -> dict[str, Any]:
    execution = dispatch_external_request(text)
    if not execution:
        return result
    status = str(execution.get("status") or "unsupported")
    result["tool_execution"] = {
        **execution,
        "executed": status == "success",
        "confirmed": False,
    }
    result["response"] = str(execution.get("message") or "这个工具目前不能执行。")
    result["processing_source"] = SOURCE_TOOL
    result["response_source"] = SOURCE_TOOL
    result["read_only"] = status != "success"
    result["trace"] = list(result.get("trace") or []) + [
        f"外部工具调度：{execution.get('tool')}",
        f"工具执行状态：{status}",
        "只有 success 才代表工具实际完成；其余状态不会向用户声称已完成",
    ]
    return result


def _apply_delete_confirmation(pending_delete: dict[str, Any]) -> dict[str, Any]:
    """Execute a cancel proposal only after the user's explicit confirmation."""
    target = db.get_reminder(pending_delete.get("id"))
    risk = agent.analyze_text("确认取消提醒")
    result: dict[str, Any] = {
        "intent": "delete_reminder",
        "risk": risk,
        "relevant_memories": [],
        "candidate_reminder": None,
        "delete_candidate": None,
        "needs_clarification": False,
        "clarification_question": "",
        "read_only": False,
        "processing_source": SOURCE_TOOL,
        "response_source": SOURCE_TOOL,
        "llm_called": False,
        "trace": ["用户明确确认取消提醒", "本地只读核对目标状态", "执行本地状态更新"],
    }
    if not target or target.get("status") != "待执行":
        result["response"] = "这条提醒已不存在或不是待执行状态，没有执行取消。"
        result["tool_execution"] = {
            "tool": "update_reminder_status",
            "status": "failed",
            "message": result["response"],
            "executed": False,
            "confirmed": True,
        }
        result["pending_delete"] = pending_delete
        result["assistant_text"] = result["response"]
        return result
    try:
        agent.execute_tool(
            "update_reminder_status",
            {"reminder_id": target["id"], "status": "已取消"},
            confirmed=True,
        )
        result["response"] = f"已经取消“{target.get('title', '')}”这条提醒。"
        result["tool_execution"] = {
            "tool": "update_reminder_status",
            "status": "success",
            "message": result["response"],
            "executed": True,
            "confirmed": True,
            "reminder_id": target["id"],
        }
        result["cancelled_reminder_id"] = target["id"]
        result["pending_delete"] = None
    except Exception as exc:
        result["response"] = f"没有取消成功：{str(exc)[:200]}"
        result["tool_execution"] = {
            "tool": "update_reminder_status",
            "status": "failed",
            "message": result["response"],
            "executed": False,
            "confirmed": True,
        }
        result["pending_delete"] = pending_delete
    result["assistant_text"] = result["response"]
    return result


def _apply_confirmation(
    result: dict[str, Any],
    pending_draft: dict[str, Any] | None,
) -> dict[str, Any]:
    execution = agent.confirm_pending_draft(pending_draft)
    operation = str((pending_draft or {}).get("operation") or "create_reminder")
    result["pending_action"] = "confirmed" if execution.get("ok") else "confirm_failed"
    result["tool_execution"] = {
        "tool": operation,
        "status": execution.get("status", "failed"),
        "message": execution.get("message", ""),
        "executed": bool(execution.get("ok")),
        "confirmed": True,
        "reminder_id": execution.get("reminder_id"),
    }
    result["processing_source"] = SOURCE_TOOL
    result["response_source"] = SOURCE_TOOL
    if execution.get("ok"):
        result["response"] = str(execution.get("message") or "提醒已保存。")
        result["candidate_reminder"] = None
        result["created_reminder_id"] = execution.get("reminder_id")
        result["needs_clarification"] = False
        result["clarification_question"] = ""
        result["read_only"] = False
    else:
        result["response"] = str(execution.get("message") or "没有保存。")
        result["candidate_reminder"] = pending_draft
        result["needs_clarification"] = True
        result["clarification_question"] = str(execution.get("message") or "")
        result["read_only"] = True
    result["trace"] = list(result.get("trace") or []) + [
        "用户明确确认了待保存的提醒草案",
        f"本地工具执行：{operation}",
        f"执行结果：{result['tool_execution']['status']}",
    ]
    return result


def run_turn(
    text: str,
    *,
    messages: list[dict[str, Any]] | None = None,
    pending_draft: dict[str, Any] | None = None,
    pending_delete: dict[str, Any] | None = None,
    conversation_state: dict[str, Any] | None = None,
    elder_name: str = "您",
    use_llm: bool = False,
    route_tools: bool = True,
) -> dict[str, Any]:
    """Run one complete chat turn and return the new dialogue state.

    ``messages`` must contain only completed prior turns (not this input). The
    caller appends the current user/assistant messages after this returns.
    """
    prior_messages = list(messages or [])

    # A pending cancel proposal is only executed after an explicit confirmation
    # in the next turn. This mirrors the UI confirmation panel.
    if pending_delete and agent._is_confirmation(text):
        return _apply_delete_confirmation(pending_delete)

    result = agent.plan_request(
        text,
        elder_name=elder_name,
        use_llm=use_llm,
        conversation_context=prior_messages,
        conversation_state=conversation_state,
        pending_draft=pending_draft,
    )

    action = str(result.get("pending_action") or "")
    new_pending_draft = pending_draft
    if action == "confirm":
        result = _apply_confirmation(result, pending_draft)
        new_pending_draft = None if result.get("pending_action") == "confirmed" else pending_draft
    elif action == "edit_draft":
        new_pending_draft = result.get("candidate_reminder") or pending_draft
    elif action == "discard":
        new_pending_draft = None
    elif action == "confirm_failed":
        new_pending_draft = pending_draft

    risk_level = str(result.get("risk", {}).get("risk_level", "R1"))
    is_tool_result = bool(result.get("tool_execution"))
    if (
        route_tools
        and not is_tool_result
        and risk_level == "R1"
        and result.get("intent") == "general_chat"
        and not result.get("pending_action")
        and not result.get("candidate_reminder")
    ):
        result = _attach_tool_result(result, text)
        if result.get("tool_execution"):
            new_pending_draft = None

    intent = str(result.get("intent") or "general_chat")
    if action not in {"edit_draft", "confirm_failed"}:
        if intent in {"create_reminder", "update_reminder"} and result.get("candidate_reminder"):
            new_pending_draft = result["candidate_reminder"]
        elif intent in {"query_reminder", "delete_reminder", "add_memory", "query_memory", "emotional_support", "contact_family"}:
            new_pending_draft = None

    new_pending_delete = pending_delete
    if intent == "delete_reminder":
        new_pending_delete = result.get("delete_candidate")
    elif intent in {"create_reminder", "update_reminder", "query_reminder", "emotional_support", "add_memory", "query_memory"}:
        new_pending_delete = None

    if action == "discard" or intent == "emotional_support":
        new_conversation_state = result.get("conversation_state") or {"topic": "general", "stage": ""}
    elif new_pending_draft:
        new_conversation_state = {"topic": "reminder_draft", "stage": "awaiting_confirmation"}
    else:
        new_conversation_state = result.get("conversation_state") or {"topic": "general", "stage": ""}

    result["assistant_text"] = assistant_text(result)
    result["pending_draft"] = new_pending_draft
    result["pending_delete"] = new_pending_delete
    result["conversation_state"] = new_conversation_state
    return result
