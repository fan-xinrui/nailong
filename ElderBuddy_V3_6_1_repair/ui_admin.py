"""V3.5 family, memory, reminder, debug and settings pages."""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any

import streamlit as st

import db
from agent import execute_tool, get_llm_config, test_llm_connection
from reminder_logic import find_reminder_conflicts
import ui_common as ui


def render_family_page() -> None:
    st.title("家属协同")
    st.write("这里显示本地记录的明确风险事件。所有通知都只是本地模拟，不会真的发送短信、微信或拨打电话。")
    st.caption("本地模拟：仅生成本地摘要和状态，不发送真实短信、微信或电话。")

    authorized = bool(st.session_state.get("family_authorized"))
    if authorized:
        st.caption("家属风险摘要授权：已获得老人同意（仅本地摘要）。")
    else:
        st.warning("尚未获得老人同意生成家属摘要。风险事件仍会本地记录，但不会标记为已通知家属。")

    events = [event for event in db.get_events(limit=200) if event["risk_level"] in {"R2", "R3", "R4"}]
    counts = {level: sum(1 for event in events if event["risk_level"] == level) for level in ("R2", "R3", "R4")}
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("待关注事件", len(events))
    col2.metric("R2", counts["R2"])
    col3.metric("R3", counts["R3"])
    col4.metric("R4", counts["R4"])

    st.caption("仅展示 R2/R3/R4；普通聊天、日程查询和普通提醒操作不会进入此列表。历史 R1 事件仍保留在数据库中，但不在此显示。")

    level_filter = st.selectbox("风险等级", ["全部", "R2", "R3", "R4"], key="v35_family_level")
    statuses = ["全部状态", "待跟进", "待老人确认/授权", "已向老人提示", "已模拟通知家属", "已联系老人", "已核实为风险", "已核实为正常", "已完成"]
    status_filter = st.selectbox("处理状态", statuses, key="v35_family_status")

    filtered = [
        event for event in events
        if (level_filter == "全部" or event["risk_level"] == level_filter)
        and (status_filter == "全部状态" or event["status"] == status_filter)
    ]
    if not filtered:
        st.info("当前筛选条件下没有风险事件。")
        return

    for event in filtered:
        with st.container(border=True):
            head_left, head_right = st.columns([4, 1])
            with head_left:
                st.markdown(f"### {event['risk_level']} · {event['category']}")
                st.caption(event["created_at"])
            with head_right:
                st.write(f"**{event['status']}**")
            st.write(f"**老人输入：** {event['input_text']}")
            st.write(f"**风险证据：** {event['evidence'] or '无明确线索'}")
            st.write(f"**建议措施：** {event['advice']}")
            st.write(f"**触发动作：** {event['action']}")
            if "模拟" in event["action"] or event["status"] == "已模拟通知家属":
                st.caption("本地模拟：没有向任何外部号码发送真实短信、微信或电话。")
            status_index = statuses.index(event["status"]) if event["status"] in statuses else 1
            new_status = st.selectbox(
                "更新处理状态", statuses[1:], index=max(0, status_index - 1),
                key=f"v35_event_status_{event['id']}",
            )
            if st.button("保存状态", key=f"v35_event_save_{event['id']}", icon=":material/save:"):
                db.update_event_status(event["id"], new_status)
                st.rerun()


def render_memory_page() -> None:
    st.title("长期记忆")
    st.write("这里保存称呼、偏好、习惯和长期信息。长期记忆不会自动生成提醒任务。")
    st.caption("不要录入身份证号、银行卡号、密码或不必要的健康隐私。")

    with st.form("v35_memory_form"):
        memory_key = st.text_input("记忆名称", placeholder="例如：称呼偏好、运动习惯", max_chars=100)
        memory_value = st.text_input("记忆内容", placeholder="例如：希望系统称呼我王奶奶", max_chars=500)
        memory_category = st.selectbox("类型", ["交互偏好", "提醒设置", "联系人设置", "服务偏好", "其他"])
        consent = st.checkbox("我确认这条信息可以保存在本地")
        save_memory = st.form_submit_button("保存记忆", type="primary")
    if save_memory:
        if not memory_key.strip() or not memory_value.strip():
            st.warning("请填写记忆名称和内容。")
        elif not consent:
            st.warning("请先确认保存授权。")
        else:
            db.add_memory(memory_key.strip(), memory_value.strip(), memory_category)
            st.success("记忆已保存。")
            st.rerun()

    search = st.text_input("搜索记忆", placeholder="输入关键词", key="v35_memory_search")
    memories = db.get_memories()
    if search.strip():
        keyword = search.strip().lower()
        memories = [
            memory for memory in memories
            if keyword in f"{memory['key']} {memory['value']} {memory['category']}".lower()
        ]
    st.caption(f"当前显示 {len(memories)} 条记忆。")
    for memory in memories:
        with st.container(border=True):
            left, right = st.columns([5, 1])
            with left:
                st.markdown(f"### {memory['key']} · {memory['category']}")
                st.write(memory["value"])
                st.caption(f"更新时间：{memory['updated_at']}")
            with right:
                if st.button("删除", key=f"v35_delete_memory_{memory['id']}", icon=":material/delete:"):
                    db.delete_memory(memory["id"])
                    st.rerun()


def _render_admin_cancel_panel() -> None:
    cancel_id = st.session_state.get("v35_admin_cancel_id")
    if cancel_id is None:
        return
    target = db.get_reminder(cancel_id)
    if not target or target.get("status") != "待执行":
        st.session_state.pop("v35_admin_cancel_id", None)
        st.warning("这条提醒已不存在或不是待执行状态。")
        return
    st.warning(f"准备取消提醒 #{target['id']}：{target['title']}（{target['remind_at']}）。")
    confirmed = st.checkbox("我确认取消这条提醒", key=f"v35_admin_cancel_confirm_{target['id']}")
    col1, col2 = st.columns(2)
    if col1.button("确认取消", type="primary", key=f"v35_admin_cancel_do_{target['id']}"):
        if not confirmed:
            st.error("请先勾选确认框。")
        else:
            execute_tool("update_reminder_status", {"reminder_id": target["id"], "status": "已取消"}, confirmed=True)
            st.session_state.pop("v35_admin_cancel_id", None)
            ui.flash(f"已取消提醒 #{target['id']}。")
            st.rerun()
    if col2.button("返回", key=f"v35_admin_cancel_abort_{target['id']}"):
        st.session_state.pop("v35_admin_cancel_id", None)
        st.rerun()


def render_reminders_page() -> None:
    ui.show_flash()
    st.title("提醒任务")
    st.write("这里管理本地提醒任务。当前版本不会自动弹窗或向外部推送通知。")
    ui.render_conflict_panel()
    _render_admin_cancel_panel()

    filter_label = st.selectbox("筛选", ["全部", "待执行", "已完成", "已取消"], key="v35_reminder_filter")
    status = None if filter_label == "全部" else filter_label
    reminders = execute_tool("list_reminders", {"status": status})["items"]
    if not reminders:
        st.info("当前筛选条件下没有提醒。")
    repeat_text = {"none": "不重复", "daily": "每天", "weekly": "每周"}
    now = datetime.now()
    for reminder in reminders:
        try:
            due = datetime.strptime(reminder["remind_at"], "%Y-%m-%d %H:%M")
            due_text = "已到期/待处理" if due < now and reminder["status"] == "待执行" else "未来任务"
        except ValueError:
            due_text = "日期格式异常"
        with st.container(border=True):
            left, right = st.columns([4, 1])
            with left:
                st.markdown(f"### #{reminder['id']} {reminder['title']}")
                st.write(f"**时间：** {reminder['remind_at']}（{due_text}）")
                st.write(f"**重复：** {repeat_text.get(reminder['repeat_rule'], reminder['repeat_rule'])}　**状态：** {reminder['status']}")
                if reminder.get("notes"):
                    st.caption(reminder["notes"])
            with right:
                if reminder["status"] == "待执行":
                    if st.button("已完成", key=f"v35_done_{reminder['id']}", icon=":material/check:"):
                        execute_tool("update_reminder_status", {"reminder_id": reminder["id"], "status": "已完成"}, confirmed=True)
                        st.rerun()
                    if st.button("取消…", key=f"v35_cancel_{reminder['id']}", icon=":material/delete:"):
                        st.session_state["v35_admin_cancel_id"] = reminder["id"]
                        st.rerun()

    with st.expander("手动新增提醒", expanded=False):
        with st.form("v35_manual_reminder"):
            title = st.text_input("事项", placeholder="例如：散步、吃药", max_chars=120)
            col1, col2 = st.columns(2)
            with col1:
                chosen_date = st.date_input("日期", value=date.today() + timedelta(days=1))
            with col2:
                chosen_time = st.time_input("时间", value=time(9, 0), step=300)
            repeat_label = st.selectbox("重复方式", ["不重复", "每天", "每周"])
            confirm = st.checkbox("我已核对并确认保存")
            submit = st.form_submit_button("保存提醒", type="primary")
        if submit:
            if not title.strip():
                st.error("请填写提醒事项。")
            elif not confirm:
                st.error("请先勾选确认框。")
            else:
                repeat_map = {"不重复": "none", "每天": "daily", "每周": "weekly"}
                proposed = {
                    "title": title.strip(),
                    "remind_at": f"{chosen_date.isoformat()} {chosen_time.strftime('%H:%M')}",
                    "repeat_rule": repeat_map[repeat_label],
                    "notes": "在提醒任务页手动创建",
                }
                conflicts = find_reminder_conflicts(
                    proposed["title"], proposed["remind_at"], proposed["repeat_rule"],
                    db.get_reminders(status="待执行", limit=500),
                )
                if conflicts:
                    st.session_state["pending_reminder_conflict_v31"] = {
                        **proposed, "source_text": "", "token": uuid.uuid4().hex[:10],
                    }
                    st.rerun()
                else:
                    execute_tool("create_reminder", proposed, confirmed=True)
                    ui.flash("提醒已保存。")
                    st.rerun()


def render_debug_page() -> None:
    st.title("系统调试")
    st.caption("老人端隐藏的技术细节集中在这里，便于排查问题；不会删除或改变任何业务数据。")
    st.markdown("处理轨迹、长期记忆检索、风险规则匹配和模型日志均保留在下方。")
    last = st.session_state.get("last_agent_result_v3")
    if not last:
        st.info("还没有请求。请先在老人端输入一句话。")
    else:
        level = last["risk"]["risk_level"]
        source_labels = {
            "local_rule": "本地规则",
            "llm": "大模型",
            "tool": "工具调度",
            "fallback": "安全回退",
        }
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("意图", str(last.get("intent")))
        col2.metric("风险等级", level)
        col3.metric(
            "处理来源",
            source_labels.get(str(last.get("processing_source")), str(last.get("processing_source") or "未标记")),
        )
        col4.metric("模型已调用", "是" if last.get("llm_called") else "否")

        with st.expander("最近一次完整结果", expanded=False):
            st.code(json.dumps(last, ensure_ascii=False, indent=2, default=str), language="json")
        with st.expander("处理轨迹", expanded=True):
            for step in last.get("trace", []):
                st.write(f"- {step}")
        with st.expander("长期记忆检索详情", expanded=False):
            memories = last.get("relevant_memories") or []
            if memories:
                st.dataframe(memories, hide_index=True)
            else:
                st.caption("本次没有检索到长期记忆。")
        with st.expander("风险规则匹配详情", expanded=True):
            risk = last.get("risk", {})
            st.write(f"**等级：** {risk.get('risk_level')}｜{risk.get('level_name')}")
            st.write(f"**分类：** {risk.get('category')}")
            for evidence in risk.get("evidence", []):
                st.write(f"- {evidence}")
            st.write(f"**建议：** {risk.get('advice')}")
        with st.expander("模型调用与异常", expanded=False):
            st.write(f"**处理来源：** {last.get('processing_source') or '未标记'}")
            st.write(f"**回复来源：** {last.get('response_source') or last.get('processing_source') or '未标记'}")
            st.write(f"**是否实际调用模型：** {'是' if last.get('llm_called') else '否'}")
            st.write(f"**规划来源：** {last.get('source')}")
            st.write(f"**模型说明：** {last.get('model_note') or '无'}")
            st.write(f"**授权状态：** {'已开启' if st.session_state.get('use_llm') else '已关闭'}")
            config = get_llm_config()
            st.write(f"**模型配置：** {'已配置' if config['configured'] else '未配置'}")
            if config["configured"]:
                st.write(f"**模型：** {config['model']}")
                st.write(f"**接口：** {config['base_url']}")
                st.write("**API Key：** 已配置（隐藏，不写入数据库）")

    st.markdown("### 数据表概览")
    memories = db.get_memories()
    reminders = db.get_reminders()
    events = db.get_events(limit=200)
    col1, col2, col3 = st.columns(3)
    col1.metric("长期记忆", len(memories))
    col2.metric("提醒任务", len(reminders))
    col3.metric("事件", len(events))
    with st.expander("长期记忆表", expanded=False):
        st.dataframe(memories, hide_index=True)
    with st.expander("提醒任务表", expanded=False):
        st.dataframe(reminders, hide_index=True)
    with st.expander("事件表", expanded=False):
        st.dataframe(events, hide_index=True)

    st.markdown("### 最近调试日志")
    logs = st.session_state.get(ui.DEBUG_KEY, [])
    if not logs:
        st.caption("还没有调试日志。")
    for entry in reversed(logs[-20:]):
        with st.expander(f"{entry['time']}｜{entry['intent']}｜{entry['risk_level']}"):
            st.json(entry)
    if logs:
        st.download_button(
            "下载调试日志",
            data=json.dumps(logs, ensure_ascii=False, indent=2),
            file_name="v35_debug_log.json",
            mime="application/json",
            icon=":material/download:",
        )


def render_settings_page() -> None:
    st.title("设置与隐私")
    st.write("这些设置立即生效。称呼、授权选择和家属摘要授权会保存到本地 SQLite；API Key 不会写入数据库。")

    st.subheader("老人称呼")
    st.text_input(
        "称呼（留空或填“您”时，助手不会使用固定姓名）",
        key="elder_name",
        max_chars=30,
        on_change=ui.persist_current_settings,
    )
    st.selectbox(
        "目标交互语言（当前仅演示文本）",
        ["普通话（当前演示）", "吴语", "粤语", "闽南语", "四川话", "其他方言"],
        key="dialect",
        on_change=ui.persist_current_settings,
    )

    st.subheader("家属风险摘要授权")
    st.checkbox(
        "已获得老人同意：允许生成家属风险事件摘要",
        key="family_authorized",
        on_change=ui.persist_current_settings,
    )
    st.caption("授权只影响本地摘要和状态显示，不会真实发送短信、微信或电话。")

    st.subheader("大模型使用")
    authorized = bool(st.session_state.get("use_llm"))
    persisted_authorized = db.get_bool_setting("use_llm", False)
    st.toggle(
        "允许将本次输入和相关记忆发送给已配置的大模型",
        key="use_llm",
        on_change=ui.persist_llm_toggle,
    )
    if authorized:
        st.success("当前授权状态：已开启。下次启动会恢复这次选择。")
    else:
        st.info("当前授权状态：已关闭（默认）。系统只使用本地规则，不会把输入或记忆发送给大模型。")
    st.caption(
        f"本地数据库记录的授权值：{'开启' if persisted_authorized else '关闭'}。"
        "关闭后，后续输入和相关记忆不会发送给模型；高风险输入始终由本地规则优先判断。"
    )

    config = get_llm_config()
    st.subheader("模型连接")
    if config["configured"]:
        st.success("已检测到完整的大模型配置。")
        st.write(f"**模型：** `{config['model']}`")
        st.write(f"**接口：** `{config['base_url']}`")
        st.write("**API Key：** 已配置（隐藏）")
    else:
        st.warning("未检测到完整配置，系统会使用本地规则。")
    st.code(
        "LLM_API_KEY=你的API_KEY\nLLM_BASE_URL=服务商兼容接口基地址\nLLM_MODEL=模型名称\nLLM_TIMEOUT_SECONDS=30",
        language="ini",
    )
    if st.button("测试大模型连接", disabled=not config["configured"], icon=":material/network_check:"):
        with st.spinner("正在发送不含个人信息的连接测试……"):
            ok, message = test_llm_connection()
        if ok:
            st.success(message)
        else:
            st.error(message)

    st.subheader("隐私边界")
    st.write("不要在对话中输入身份证号、银行卡号、密码或验证码。风险事件只保存在本地 SQLite；家属端看到的是本地记录和模拟摘要。")
