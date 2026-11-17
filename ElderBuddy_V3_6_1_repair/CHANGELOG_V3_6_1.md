# CHANGELOG V3.6.1

- 版本：V3.6.1（基于 V3.6_stage2_tool_routing）
- 类型：专项问题修复，不是重写
- 原始 V3.5.1 / V3.6 源码：保留在原目录，未覆盖
- 新工程目录：`ElderBuddy_V3_6_1_repair`

## 一、第一优先级：多轮对话与情绪交流

### 问题

情绪交流第二轮“也没什么特别的事情，就是觉得没人陪我说话”不含原有短关键词，且句子较长，未被识别为情绪延续，落入 `general_chat` 的旧功能介绍兜底。

### 修改

- `agent.py`
  - 新增 `conversation_state`（`topic` / `stage`）参数，纳入意图判断。
  - 新增 `_is_emotion_continuation()`：当上一轮助手为情绪支持，或显式状态为 `emotional_support` 时，非任务类输入继续情绪交流。
  - 保留并扩展 `_is_emotion_followup()`：短回复仍需上一条助手明确邀请，避免把任意“不好”误判为情绪。
  - 扩展情绪线索：孤独、独处、无聊、孩子忙、不想说、算了等。
  - 重写 `_emotional_support_plan()`：按“孤独 / 想念孩子 / 好转 / 不想说 / 继续倾听 / 首次邀请”分别回应，并根据 `stage` 避免重复同一句话。
  - 明确任务请求优先于情绪延续：`_looks_like_other_topic()` 与 `has_explicit_task_intent()` 共同判断。
  - 情绪支持仍为 `read_only=true`，不写记忆、不建提醒。
- `logic.py`
  - 新增 `has_contact_family_intent()`、`has_explicit_task_intent()`。
- `dialog.py`
  - 新增与 Streamlit 无关的 `run_turn()`，统一管理对话状态、待确认草案、工具结果和最终回复。
- `ui_common.py`
  - 在 session state 中保存 `v361_conversation_state`；每次回合更新。
  - 清空对话时同步清空对话状态、待确认草案和取消候选。

### 结果

连续四轮情绪交流均保持 `emotional_support`，不再出现“目前可以查询已有提醒、检索长期记忆……”的功能列表。

## 二、第二优先级：大模型授权状态持久化

### 问题

`use_llm` 只存在浏览器 session state，刷新或重启后回到默认 `False`。

### 修改

- `db.py`
  - 增量创建 `settings (key TEXT PRIMARY KEY, value TEXT, updated_at TEXT)`。
  - 新增 `get_setting / set_setting / get_bool_setting / set_bool_setting`。
  - 仅允许持久化 `use_llm`、`elder_name`、`dialect`、`family_authorized`；API Key 等键会被拒绝。
  - `init_db()` 使用 `CREATE TABLE IF NOT EXISTS`，不删除原有数据。
- `ui_common.py`
  - `init_state()` 从 SQLite 恢复 `use_llm`，默认仍为 `False`。
  - `save_llm_authorization()` / `persist_llm_toggle()` 写入 SQLite。
- `ui_admin.py`
  - 设置页开关使用 `on_change` 持久化。
  - 页面明确显示“当前授权状态：已开启/已关闭”，并显示数据库记录值。
  - 关闭时明确提示：后续输入和相关记忆不会发送给模型。

### 结果

- 用户主动开启后，重启恢复开启；主动关闭后，重启保持关闭。
- 默认状态仍为关闭。
- API Key 不进入 SQLite。

## 三、第三优先级：模型实际调用路径与处理来源

### 修改

- `agent.py`
  - 新增处理来源常量与字段：
    - `processing_source`: `local_rule` / `llm` / `tool` / `fallback`
    - `response_source`: 最终回复来源
    - `llm_called`: 是否真实调用成功
  - 只有 `_post_chat()` 成功返回后才设置 `llm_called=True`；异常路径设置为 `fallback`。
  - 授权调用时携带 `_bounded_history()`：最近 8 条、每条最多 300 字；不发送 payload 元数据。
  - 模型提示词明确要求延续上下文、不要功能列表、不要每句称呼姓名。
  - 支持模型返回 JSON 或纯文本：普通聊天纯文本可直接作为自然回复；提醒/任务仍必须通过本地槽位校验。
  - 模型返回的功能列表模板会被 `_natural_general_reply()` 替换。
  - 提醒/修改的日期和时间由本地解析结果覆盖，模型不能编造时间。
- `ui_admin.py`
  - 调试页新增“处理来源”“模型已调用”“回复来源”。
  - 调试日志记录 `processing_source`、`response_source`、`llm_called`、`tool_executed`。

### 结果

页面显示“已配置”不再等于“已使用”；调试页能区分本地规则、大模型、工具和安全回退。

## 四、第四优先级：提醒任务判断

### 修改

- `logic.py`
  - 新增自然时间问法：“什么时候 / 啥时候 / 几点 / 何时 / 哪一天”。
  - 查询判断允许“日期 + 活动 + 问句”，支持“我明天什么时候去散步？”。
  - 保留“提醒我……”的创建优先规则，避免查询路径吞掉创建。
- `agent.py`
  - `_detect_reminder_change()` 支持不带“提醒”二字但含明确活动的情况；修改草案增加 `reminder_id` / `source_reminder_id`。
  - 新增 `_detect_pending_draft_action()`：
    - “改成下午五点” → 修改未保存草案，不写库。
    - “确认 / 可以 / 好的 / 保存” → 提议确认，由 `dialog.py` 执行。
    - “算了 / 不用了 / 不保存” → 放弃草案。
  - 新增 `confirm_pending_draft()`：唯一从对话确认写入提醒的入口；更新操作必须带 `reminder_id`。
  - 重复确认由数据库重复检查拦截，不会创建第二条。
  - 创建/修改的确认话术由本地槽位生成，例如“明天下午三点提醒您去散步，可以吗？”。
- `dialog.py`
  - 确认后实际执行 `create_reminder` / `update_reminder`，返回真实编号和执行状态。
  - 修改成功不新增行，只更新原提醒。
  - 取消草案确认后实际更新状态为“已取消”。

### 结果

报告中的四轮提醒场景已通过真实业务流程测试：确认前 0 条，确认后 1 条，修改关联原记录，查询返回数据库真实时间。

## 五、第五优先级：外部工具调用与执行反馈

### 修改

- `core/request_router.py`
  - 收紧天气/地图/豆包识别：必须同时有服务领域和明确请求语义。
  - “今天天气真好”不再触发天气工具。
  - 未接通工具返回诚实的 `unsupported` 文案，并提供替代做法。
  - 工具结果包含 `executed` 字段。
- `core/dispatcher.py`
  - 统一校验状态：`success / failed / pending_user_action / launched_only / unsupported`。
  - `planned` / `unavailable` 工具直接返回 `unsupported`。
- `tools/base.py`
  - `ToolResult` 构造时校验状态值。
- `tools/bootstrap.py`
  - 外部工具保持 `availability="unavailable"`，不标记 `tested`。
- `dialog.py`
  - 工具调度结果与最终回复绑定；只有 `success` 才能说完成。
  - 失败/未接通时使用 `_honest_message` 的说明和替代方案。

### 结果

普通聊天不再因单个“天气”词被劫持；未接通工具不会回复“已经完成”。

## 六、第六优先级：回复质量

### 修改

- `agent.py`
  - 新增 `_natural_general_reply()`：问候、感谢、告别、天气陈述、吃饭、普通问题分别自然回应。
  - 删除旧的功能列表兜底。
  - 默认界面称呼从固定“王奶奶”改为“您”；只有当前资料明确填写姓名时才使用姓名。
  - 情绪回复使用口语化短句，不使用诊断式表达。
- `ui_common.py`
  - 默认 `elder_name` 从 SQLite 读取，默认“您”。
- `ui_admin.py`
  - 设置页说明：留空或填“您”时助手不会使用固定姓名。

## 七、测试与交付

- 新增 46 项 V3.6.1 回归测试：
  - `tests/test_v361_dialogue.py`（13）
  - `tests/test_v361_reminders_flow.py`（10）
  - `tests/test_v361_memory.py`（2）
  - `tests/test_v361_settings.py`（8）
  - `tests/test_v361_tools.py`（8）
  - `tests/test_v361_risk.py`（5）
- 原有 94 项测试全部保留。
- 最终：`140 passed, 29 subtests passed`，`failed=0`，`skipped=0`。
- 原 V3.4 的 `test_general_chat_does_not_create_family_event` 中“我今天心情不太好”的预期意图由 `general_chat` 更新为 `emotional_support`，因为 V3.5.1 已明确将该类表达归入情绪支持；测试未被删除，原有的“不创建家属事件”断言仍保留。

## 八、未修改/未声称的部分

- 外部天气、地图、豆包仍未接通真实接口，保持 `unavailable`。
- 家属通知仍是本地模拟。
- 没有新增真实定时推送、语音识别、方言识别。
- 未将 `.env`、真实 API Key、`.venv`、缓存或临时测试目录放入交付 ZIP。
