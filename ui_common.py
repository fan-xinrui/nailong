"""V3.6.1 elder-facing UI and shared Streamlit helpers.

Business logic stays in logic.py, agent.py, db.py, dialog.py and
reminder_logic.py. This module only turns those results into elderly-friendly
screens and keeps the debug details in session state for the separate debug
page. The user's explicit LLM authorization is read from and written to SQLite.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any

import streamlit as st

import db
import dialog
from agent import (
    build_family_event,
    execute_tool,
    query_reminder,
)
from reminder_logic import find_reminder_conflicts, infer_source_reminder_id

CHAT_KEY = "v35_chat_messages"
DEBUG_KEY = "v35_debug_log"
PENDING_TOKEN_KEY = "v35_pending_token"
DELETE_KEY = "v35_delete_candidate"
FLASH_KEY = "reminder_flash_v31"
CONVERSATION_STATE_KEY = "v361_conversation_state"


def _persisted_bool(key: str, default: bool = False) -> bool:
    try:
        return db.get_bool_setting(key, default)
    except Exception:
        return default


def _persisted_text(key: str, default: str) -> str:
    try:
        value = db.get_setting(key)
        return default if value is None else str(value)
    except Exception:
        return default


def init_state() -> None:
    # V3.6.1: the profile default is "您" rather than an invented name. When the
    # user has saved a name in settings, that saved value is restored.
    st.session_state.setdefault("elder_name", _persisted_text("elder_name", "您"))
    st.session_state.setdefault("dialect", _persisted_text("dialect", "普通话（当前演示）"))
    st.session_state.setdefault("family_authorized", _persisted_bool("family_authorized", False))
    # The model switch defaults to OFF and is only restored after an explicit,
    # persisted user choice. It is never auto-enabled.
    st.session_state.setdefault("use_llm", _persisted_bool("use_llm", False))
    st.session_state.setdefault(CHAT_KEY, [])
    st.session_state.setdefault(DEBUG_KEY, [])
    st.session_state.setdefault("last_agent_result_v3", None)
    st.session_state.setdefault("last_user_text_v3", "")
    st.session_state.setdefault("last_event_id_v3", None)
    st.session_state.setdefault("pending_reminder_v3", None)
    st.session_state.setdefault(PENDING_TOKEN_KEY, "")
    st.session_state.setdefault("pending_reminder_conflict_v31", None)
    st.session_state.setdefault("v35_admin_cancel_id", None)
    st.session_state.setdefault(DELETE_KEY, None)
    st.session_state.setdefault(CONVERSATION_STATE_KEY, {"topic": "general", "stage": ""})


def save_llm_authorization(enabled: bool) -> None:
    """Persist the user's explicit switch value; never persist the API key."""
    st.session_state["use_llm"] = bool(enabled)
    db.set_bool_setting("use_llm", bool(enabled))


def persist_llm_toggle() -> None:
    """Streamlit on_change callback for the model switch."""
    save_llm_authorization(bool(st.session_state.get("use_llm")))


def persist_current_settings() -> None:
    """Persist allow-listed profile fields edited on the settings page."""
    for key in ("elder_name", "dialect"):
        if key in st.session_state:
            db.set_setting(key, str(st.session_state[key]))
    if "family_authorized" in st.session_state:
        db.set_bool_setting("family_authorized", bool(st.session_state["family_authorized"]))


def flash(message: str) -> None:
    st.session_state[FLASH_KEY] = message


def show_flash() -> None:
    if st.session_state.get(FLASH_KEY):
        st.success(st.session_state.pop(FLASH_KEY), icon=":material/check_circle:")


def append_message(role: str, content: str, payload: dict[str, Any] | None = None) -> None:
    st.session_state[CHAT_KEY].append({"role": role, "content": content, "payload": payload})


def clear_chat() -> None:
    st.session_state[CHAT_KEY] = []
    st.session_state[CONVERSATION_STATE_KEY] = {"topic": "general", "stage": ""}
    st.session_state["pending_reminder_v3"] = None
    st.session_state[DELETE_KEY] = None
    st.session_state.pop("pending_reminder_conflict_v31", None)


def human_date(value: str) -> str:
    if not value:
        return "日期待确认"
    try:
        target = date.fromisoformat(value)
    except ValueError:
        return value
    delta = (target - date.today()).days
    label = {0: "今天", 1: "明天", 2: "后天", 3: "大后天"}.get(delta)
    return f"{label}（{target.isoformat()}）" if label else target.isoformat()


def assistant_text(result: dict[str, Any]) -> str:
    """Delegate the elder-facing text to the pure dialogue module."""
    return dialog.assistant_text(result)


def process_prompt(prompt: str, *, source: str = "chat") -> dict[str, Any] | None:
    prompt = str(prompt or "").strip()
    if not prompt:
        return None

    # Only completed prior turns are sent as bounded context. The current input
    # is appended after the snapshot so it is not duplicated in the history.
    prior_messages = list(st.session_state.get(CHAT_KEY, []))
    append_message("user", prompt)
    result = dialog.run_turn(
        prompt,
        messages=prior_messages,
        pending_draft=st.session_state.get("pending_reminder_v3"),
        pending_delete=st.session_state.get(DELETE_KEY),
        conversation_state=st.session_state.get(CONVERSATION_STATE_KEY),
        elder_name=st.session_state.get("elder_name", "您"),
        use_llm=bool(st.session_state.get("use_llm")),
        route_tools=True,
    )

    st.session_state["last_agent_result_v3"] = result
    st.session_state["last_user_text_v3"] = prompt
    st.session_state[CONVERSATION_STATE_KEY] = result.get(
        "conversation_state", {"topic": "general", "stage": ""}
    )

    read_only = bool(result.get("read_only"))
    event = None if read_only else build_family_event(
        prompt,
        result["risk"],
        family_authorized=bool(st.session_state.get("family_authorized")),
    )
    event_id = None
    if event:
        event_id = db.add_event(**event)
    st.session_state["last_event_id_v3"] = event_id

    pending_draft = result.get("pending_draft")
    intent = result.get("intent")
    draft_allowed = pending_draft is not None and intent in {
        "create_reminder",
        "update_reminder",
    }
    st.session_state["pending_reminder_v3"] = pending_draft if draft_allowed else None
    if draft_allowed:
        st.session_state[PENDING_TOKEN_KEY] = uuid.uuid4().hex[:8]
    else:
        st.session_state.pop("pending_reminder_conflict_v31", None)
    st.session_state[DELETE_KEY] = result.get("pending_delete")

    tool_execution = result.get("tool_execution") or {}
    st.session_state[DEBUG_KEY].append({
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": source,
        "prompt": prompt,
        "intent": result.get("intent"),
        "risk_level": result["risk"]["risk_level"],
        "risk_category": result["risk"]["category"],
        "plan_source": result.get("source"),
        "processing_source": result.get("processing_source"),
        "response_source": result.get("response_source"),
        "llm_called": bool(result.get("llm_called")),
        "model_note": result.get("model_note", ""),
        "pending_action": result.get("pending_action"),
        "event_id": event_id,
        "query_count": (result.get("query_result") or {}).get("count"),
        "tool_name": tool_execution.get("tool"),
        "tool_status": tool_execution.get("status"),
        "tool_availability": tool_execution.get("availability"),
        "tool_executed": tool_execution.get("executed"),
    })
    st.session_state[DEBUG_KEY] = st.session_state[DEBUG_KEY][-50:]

    append_message("assistant", result.get("assistant_text") or assistant_text(result), result)
    return result


def render_risk_alert(risk: dict[str, Any]) -> None:
    level = str(risk.get("risk_level", "R1"))
    advice = str(risk.get("advice", ""))
    if level == "R4":
        st.error(advice, title="请先确保安全", icon=":material/health_and_safety:")
    elif level == "R3":
        st.error(advice, title="风险很高：请先停下来", icon=":material/front_hand:")
    elif level == "R2":
        st.warning(advice, title="这条信息需要核实", icon=":material/search:")


def render_query_items(query: dict[str, Any]) -> None:
    items = query.get("items") or []
    if not items:
        return
    repeat_text = {"none": "不重复", "daily": "每天", "weekly": "每周"}
    with st.container(border=True):
        for item in items:
            when = item.get("scheduled_time", "")
            if query.get("window", {}).get("is_range"):
                when = f"{item.get('occur_date', '')} {when}"
            st.markdown(f"**{when} · {item.get('title', '')}**")
            st.caption(repeat_text.get(item.get("repeat_rule"), item.get("repeat_rule")))


def render_chat_history() -> None:
    messages = st.session_state.get(CHAT_KEY, [])
    if not messages:
        with st.container(border=True):
            st.markdown("**您可以这样说：**")
            st.write("“明天早上10点提醒我散步”")
            st.write("“我明天有什么安排？”")
            st.write("“我今天心情不太好。”")
        return
    for message in messages:
        role = message.get("role", "assistant")
        avatar = ":material/person:" if role == "user" else ":material/volunteer_activism:"
        with st.chat_message(role, avatar=avatar):
            st.markdown(message.get("content", ""))
            payload = message.get("payload") or {}
            risk = payload.get("risk") if isinstance(payload, dict) else None
            if risk and risk.get("risk_level") in {"R2", "R3", "R4"}:
                render_risk_alert(risk)
            query = payload.get("query_result") if isinstance(payload, dict) else None
            if query:
                render_query_items(query)
            tool_execution = payload.get("tool_execution") if isinstance(payload, dict) else None
            if tool_execution:
                status_labels = {
                    "success": "工具执行成功",
                    "failed": "工具执行失败",
                    "pending_user_action": "等待您确认",
                    "launched_only": "已生成打开应用请求，尚未确认应用内操作",
                    "unsupported": "当前尚未接通",
                }
                st.caption(
                    f"工具状态：{status_labels.get(tool_execution.get('status'), tool_execution.get('status'))}"
                    f" · 接入方式：{tool_execution.get('invoke_mode', '未知')}"
                    f" · 配置状态：{tool_execution.get('availability', '未知')}"
                )


def render_today_summary() -> None:
    today = query_reminder("今天")
    with st.container(border=True):
        st.markdown("#### 今天的安排")
        if today["items"]:
            for item in today["items"][:4]:
                st.markdown(f"**{item.get('scheduled_time', '')} · {item.get('title', '')}**")
            if today["count"] > 4:
                st.caption(f"还有 {today['count'] - 4} 条，可在“提醒任务”页查看")
        else:
            st.write(today["summary"])


def _quick_reply(text: str) -> None:
    append_message("assistant", text)
    st.rerun()


def render_quick_actions() -> None:
    st.markdown("### 我可以帮您")
    left, right = st.columns(2)
    with left:
        if st.button("今天有什么安排？", key="v35_quick_today", icon=":material/today:", width="stretch"):
            process_prompt("今天有什么安排？", source="quick_action")
            st.rerun()
        if st.button("我想聊聊天", key="v35_quick_chat", icon=":material/chat:", width="stretch"):
            _quick_reply("好呀，我陪您说说话。今天过得怎么样？")
    with right:
        if st.button("帮我设置提醒", key="v35_quick_create", icon=":material/add_alarm:", width="stretch"):
            _quick_reply("好的，请告诉我事项和时间，例如“明天上午10点提醒我散步”。我先不创建，等您说清楚。")
        if st.button("帮我看看这条信息是否可疑", key="v35_quick_scam", icon=":material/search:", width="stretch"):
            _quick_reply("可以，请把那条信息粘贴到下面。我会先帮您看看，不会自动通知任何人。")


def render_pending_reminder() -> None:
    pending = st.session_state.get("pending_reminder_v3")
    if not pending:
        return
    token = st.session_state.get(PENDING_TOKEN_KEY, "draft")
    operation = pending.get("operation", "create_reminder")
    st.markdown("### " + ("请核对修改内容" if operation == "update_reminder" else "请核对这条提醒"))
    if pending.get("clarification_question"):
        st.warning(pending["clarification_question"])
    if pending.get("time_suggested_from_memory"):
        st.info("时间参考了已保存的长期记忆，请确认这次是否沿用。")

    proposed_date = pending.get("reminder_date") or ""
    proposed_time = pending.get("reminder_time") or ""
    try:
        date_default = date.fromisoformat(proposed_date) if proposed_date else date.today() + timedelta(days=1)
    except ValueError:
        date_default = date.today() + timedelta(days=1)
    try:
        time_default = time.fromisoformat(proposed_time) if proposed_time else time(9, 0)
    except ValueError:
        time_default = time(9, 0)

    with st.form(f"v35_confirm_reminder_{token}"):
        reminder_title = st.text_input(
            "提醒事项", value=pending.get("title") or "待确认事项", max_chars=120,
            key=f"v35_title_{token}",
        )
        date_col, time_col = st.columns(2)
        with date_col:
            chosen_date = st.date_input("日期", value=date_default, key=f"v35_date_{token}")
        with time_col:
            chosen_time = st.time_input("时间", value=time_default, step=300, key=f"v35_time_{token}")
        repeat_labels = {"不重复": "none", "每天": "daily", "每周": "weekly"}
        reverse_repeat = {v: k for k, v in repeat_labels.items()}
        default_repeat = pending.get("repeat_rule", "none")
        if default_repeat not in reverse_repeat:
            default_repeat = "none"
        repeat_label = st.selectbox(
            "重复方式", list(repeat_labels), index=list(repeat_labels.values()).index(default_repeat),
            key=f"v35_repeat_{token}",
        )
        notes = st.text_input("备注（可选）", value="由系统整理，经用户确认后保存", key=f"v35_notes_{token}")
        confirm_save = st.checkbox("我已核对事项、日期和时间，确认保存", key=f"v35_save_confirm_{token}")
        save_reminder = st.form_submit_button("确认保存", type="primary")

    if save_reminder:
        if not confirm_save:
            st.error("请先勾选确认框。")
        elif not reminder_title.strip():
            st.error("提醒事项不能为空。")
        else:
            proposed = {
                "title": reminder_title.strip(),
                "remind_at": f"{chosen_date.isoformat()} {chosen_time.strftime('%H:%M')}",
                "repeat_rule": repeat_labels[repeat_label],
                "notes": notes,
                "operation": operation,
            }
            conflicts = find_reminder_conflicts(
                proposed["title"], proposed["remind_at"], proposed["repeat_rule"],
                db.get_reminders(status="待执行", limit=500),
            )
            if conflicts or operation == "update_reminder":
                st.session_state["pending_reminder_conflict_v31"] = {
                    **proposed,
                    "source_text": st.session_state.get("last_user_text_v3", ""),
                    "token": uuid.uuid4().hex[:10],
                }
                st.session_state["pending_reminder_v3"] = None
                st.rerun()
            else:
                try:
                    result = execute_tool("create_reminder", proposed, confirmed=True)
                    flash(f"已保存提醒 #{result['reminder_id']}。")
                    st.session_state["pending_reminder_v3"] = None
                    st.rerun()
                except Exception as exc:
                    st.error(f"保存失败：{str(exc)[:220]}")


def _clear_conflict(message: str) -> None:
    st.session_state.pop("pending_reminder_conflict_v31", None)
    flash(message)
    st.rerun()


def _render_conflict_panel() -> None:
    pending = st.session_state.get("pending_reminder_conflict_v31")
    if not pending:
        return
    token = str(pending.get("token") or "conflict")
    st.markdown("### 需要核对已有提醒")
    st.write(
        f"待处理：**{pending['title']}**｜{pending['remind_at']}｜"
        f"{ {'none':'不重复','daily':'每天重复','weekly':'每周重复'}.get(pending['repeat_rule'], pending['repeat_rule']) }"
    )
    conflicts = find_reminder_conflicts(
        pending["title"], pending["remind_at"], pending["repeat_rule"],
        db.get_reminders(status="待执行", limit=500),
    )
    if not conflicts:
        if pending.get("operation") == "update_reminder":
            st.warning("这是修改请求，但当前没有找到匹配的待执行提醒。系统不会自动把修改变成新增。")
            explicit_new = st.checkbox("我确认原提醒不存在，仍要作为新提醒创建", key=f"v35_missing_new_confirm_{token}")
            if st.button("明确改为新建提醒", key=f"v35_missing_new_save_{token}", type="primary"):
                if not explicit_new:
                    st.error("请先勾选确认框。")
                else:
                    try:
                        execute_tool("create_reminder", {
                            "title": pending["title"], "remind_at": pending["remind_at"],
                            "repeat_rule": pending["repeat_rule"],
                            "notes": pending.get("notes", "用户确认原提醒不存在后改为新建"),
                        }, confirmed=True)
                        _clear_conflict("已按您的明确选择新建提醒。")
                    except Exception as exc:
                        st.error(f"保存失败：{str(exc)[:220]}")
            if st.button("取消本次修改", key=f"v35_missing_cancel_{token}"):
                _clear_conflict("已取消本次修改。")
            return

        st.info("此前发现的冲突提醒现在已不存在。请再次核对后保存。")
        confirm_new = st.checkbox("我已核对，确认保存这条提醒", key=f"v35_no_conflict_confirm_{token}")
        if st.button("保存提醒", key=f"v35_no_conflict_save_{token}", type="primary"):
            if not confirm_new:
                st.error("请先勾选确认框。")
            else:
                try:
                    execute_tool("create_reminder", {
                        "title": pending["title"], "remind_at": pending["remind_at"],
                        "repeat_rule": pending["repeat_rule"],
                        "notes": pending.get("notes", "冲突已消失后确认保存"),
                    }, confirmed=True)
                    _clear_conflict("提醒已保存。")
                except Exception as exc:
                    st.error(f"保存失败：{str(exc)[:220]}")
        if st.button("取消本次操作", key=f"v35_no_conflict_cancel_{token}"):
            _clear_conflict("已取消本次操作。")
        return

    exact_count = sum(1 for item in conflicts if item["same_schedule"])
    if pending.get("operation") == "update_reminder":
        st.info("这是修改请求。请核对要修改的提醒编号、原时间和新时间。")
    elif exact_count:
        st.warning("发现同一事项在相同时间重叠。建议保留已有提醒，或明确选择修改。")
    else:
        st.warning("发现相同/相似事项，但时间或重复方式不同。建议修改已有提醒，而不是直接新增。")

    labels = {
        int(item["reminder"]["id"]): (
            f"#{item['reminder']['id']}｜{item['reminder']['title']}｜{item['reminder']['remind_at']}｜"
            f"{ {'none':'不重复','daily':'每天重复','weekly':'每周重复'}.get(item['reminder'].get('repeat_rule'), item['reminder'].get('repeat_rule')) }"
        )
        for item in conflicts
    }
    source_text = str(pending.get("source_text") or "")
    suggested_id = infer_source_reminder_id(source_text, pending["remind_at"], conflicts)
    ids = list(labels)
    default_index = ids.index(suggested_id) if suggested_id in ids else 0
    if suggested_id is not None:
        st.info(f"根据您刚才的原话，建议核对提醒 #{suggested_id}。这只是预选，请确认后再操作。")
    else:
        st.caption("如果是在修改旧提醒，请仔细核对下面的编号和原时间；无法唯一确定时，系统不会替您猜测。")

    chosen_id = st.selectbox(
        "选择要处理的已有提醒", options=ids, index=default_index,
        format_func=lambda value: labels[value], key=f"v35_conflict_target_{token}",
    )
    chosen = next(item for item in conflicts if int(item["reminder"]["id"]) == int(chosen_id))
    # A modification request should default to "modify the selected reminder",
    # not "discard the change", even when the old time was not stated in words.
    default_action = 1 if pending.get("operation") == "update_reminder" else 0

    action_options = [
        "保留已有提醒并放弃本次",
        "修改选中的已有提醒为本次设置",
        "仍然新增一条独立提醒（我确认需要多条）",
        "取消本次操作",
    ]
    action = st.radio("如何处理？", action_options, index=default_action, key=f"v35_conflict_action_{token}")
    if action == action_options[1]:
        st.warning(
            f"将修改选中的提醒 {labels[int(chosen_id)]}，更新为 "
            f"{pending['title']}｜{pending['remind_at']}。请核对编号。"
        )
    if action == action_options[2]:
        st.warning("这会明确创建另一条同事项提醒。只有确定确实需要多条时才选择。")
    confirmed = st.checkbox("我已查看现有提醒与新安排，确认执行上面的处理方式", key=f"v35_conflict_confirm_{token}")
    if st.button("确认处理", type="primary", key=f"v35_conflict_resolve_{token}"):
        if not confirmed:
            st.error("请先勾选确认框。")
        elif action == action_options[0]:
            _clear_conflict("已保留现有提醒，本次未保存。")
        elif action == action_options[3]:
            _clear_conflict("已取消本次提醒操作。")
        elif action == action_options[1]:
            try:
                execute_tool("update_reminder", {
                    "reminder_id": int(chosen_id), "title": pending["title"],
                    "remind_at": pending["remind_at"], "repeat_rule": pending["repeat_rule"],
                    "notes": pending.get("notes", "通过冲突处理流程修改"),
                }, confirmed=True)
                _clear_conflict(f"已更新提醒 #{chosen_id}。")
            except Exception as exc:
                st.error(f"未能修改提醒：{str(exc)[:240]}")
        else:
            try:
                result = execute_tool("create_reminder", {
                    "title": pending["title"], "remind_at": pending["remind_at"],
                    "repeat_rule": pending["repeat_rule"],
                    "notes": pending.get("notes", "经冲突核对后明确新增"),
                }, confirmed=True, allow_duplicate=True)
                _clear_conflict(f"已新增提醒 #{result['reminder_id']}。")
            except Exception as exc:
                st.error(f"新增失败：{str(exc)[:240]}")


def render_conflict_panel() -> None:
    """Public wrapper used by the elder and reminder pages."""
    _render_conflict_panel()


def render_delete_confirmation() -> None:
    candidate = st.session_state.get(DELETE_KEY)
    if not candidate:
        return
    st.markdown("### 请确认是否取消这条提醒")
    st.warning(
        f"提醒 #{candidate.get('id')}｜{candidate.get('title')}｜"
        f"{candidate.get('remind_at')}。取消后状态会变为“已取消”，历史记录仍保留。"
    )
    confirmed = st.checkbox("我已核对编号和时间，确认取消", key=f"v35_delete_confirm_{candidate.get('id')}")
    col1, col2 = st.columns(2)
    if col1.button("确认取消", type="primary", key=f"v35_delete_do_{candidate.get('id')}"):
        if not confirmed:
            st.error("请先勾选确认框。")
        else:
            target = db.get_reminder(candidate.get("id"))
            if not target or target.get("status") != "待执行":
                st.error("这条提醒已不存在或不是待执行状态。")
            else:
                try:
                    execute_tool("update_reminder_status", {
                        "reminder_id": candidate.get("id"), "status": "已取消",
                    }, confirmed=True)
                    st.session_state[DELETE_KEY] = None
                    flash(f"已取消提醒 #{candidate.get('id')}。")
                    st.rerun()
                except Exception as exc:
                    st.error(f"取消失败：{str(exc)[:220]}")
    if col2.button("保留这条提醒", key=f"v35_delete_abort_{candidate.get('id')}"):
        st.session_state[DELETE_KEY] = None
        st.rerun()


def render_elder_page() -> None:
    show_flash()
    _render_conflict_panel()

    name = st.session_state.get("elder_name", "王奶奶")
    hour = datetime.now().hour
    greeting = "早上好" if hour < 11 else ("中午好" if hour < 14 else ("下午好" if hour < 18 else "晚上好"))
    st.markdown(f"## {greeting}，{name}")
    st.caption("今天想做什么，直接告诉我就好。")

    with st.container(horizontal=True, horizontal_alignment="right"):
        if st.button("清空对话", key="v35_clear_chat", icon=":material/refresh:"):
            clear_chat()
            st.rerun()

    render_today_summary()
    st.space("small")
    render_quick_actions()
    st.markdown("### 我们的对话")
    render_chat_history()
    render_pending_reminder()
    render_delete_confirmation()

    prompt = st.chat_input("请告诉我您想做什么…", key="v35_chat_input")
    if prompt:
        process_prompt(prompt)
        st.rerun()

