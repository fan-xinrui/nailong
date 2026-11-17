# BUG_FIX_REPORT — ElderBuddy V3.6.1

本报告按用户给出的优先级记录：现象、根因、修改点、验证结果。所有结论来自实际代码与测试运行，不以页面显示代替真实执行。

## 1. 情绪交流第二轮变成功能介绍

### 现象

```text
用户：今天心情不太好，一个人在家感觉挺无聊的。
助手：……愿意和我说说，是什么事情让您心情不好吗？
用户：也没什么特别的事情，就是觉得没人陪我说话。
助手：我收到您的表达。目前可以查询已有提醒、检索长期记忆、添加长期记忆……
```

### 根因

- `agent.plan_request()` 只用 `_has_emotion_expression()` 的关键词表判断情绪。
- `_is_emotion_followup()` 只接受 8 字以内且命中固定短句的回答。
- “也没什么特别的事情，就是觉得没人陪我说话”既不含原关键词，也超过 8 字，因此落入 `general_chat`。
- `_local_plan()` 的 `general_chat` 兜底固定输出功能介绍。

### 修改

- `agent.py`
  - `plan_request()` 新增 `conversation_state`，在判断前读取当前 `topic/stage`。
  - 新增 `_is_emotion_continuation()`：上一轮助手为情绪支持或状态为 `emotional_support` 时，非任务输入继续情绪交流。
  - 扩展情绪线索，增加“没人陪我说话 / 一个人在家 / 无聊 / 孩子都很忙 / 算了 / 不想说”等。
  - `_emotional_support_plan()` 按内容与阶段分别回应，避免重复同一句。
  - 明确任务请求优先：`has_explicit_task_intent()` 与 `_looks_like_other_topic()` 会结束情绪话题。
  - 情绪支持 `read_only=True`，不写记忆、不建提醒。
- `ui_common.py`
  - session state 保存 `v361_conversation_state`，每次回合更新。

### 验证

新增 `tests/test_v361_dialogue.py::test_continuous_emotional_conversation_keeps_topic`，四轮均为 `emotional_support`，数据库 0 条提醒、0 条记忆，回复不含功能列表。

实际运行输出（节选）：

```text
用户：也没什么特别的事情，就是觉得没人陪我说话。
助手：我明白，您说的是身边没人陪着说说话。一个人待久了，心里会空落落的。
      您愿意说说今天都做了些什么吗？不想说也没关系。

用户：有时候觉得孩子都很忙。
助手：孩子们忙起来，想见一面也不容易，心里惦记他们，这很正常。

用户：算了，不说了。
助手：好，不说了，没关系。我就在这儿陪着您……
```

## 2. 大模型开关自行恢复关闭

### 根因

`ui_common.init_state()` 每次都 `setdefault("use_llm", False)`；开关只存在于浏览器 session state，没有持久化。

### 修改

- `db.py`
  - 增量创建 `settings` 表；`CREATE TABLE IF NOT EXISTS`，不删除原有表/数据。
  - 新增 `get_setting / set_setting / get_bool_setting / set_bool_setting`。
  - 白名单只允许 `use_llm`、`elder_name`、`dialect`、`family_authorized`。
- `ui_common.py`
  - `init_state()` 从 SQLite 读取 `use_llm`，默认 `False`。
  - 新增 `save_llm_authorization()` 与 `persist_llm_toggle()`。
- `ui_admin.py`
  - 设置页开关 `on_change` 持久化。
  - 页面显示“当前授权状态：已开启/已关闭”和数据库记录值。

### 验证

- `tests/test_v361_settings.py`：默认关闭、开启后持久、关闭后持久、API Key 不能写入、重复 `init_db()` 不丢数据。
- 使用 Streamlit 测试桩模拟重启：`save_llm_authorization(True)` → 清空 session → `init_state()` 恢复 `True`。
- 实际运行 UI 流程检查：`restored use_llm: True`。

## 3. 页面显示模型已配置，但实际没有走模型

### 根因

- 旧调试页用 `"大模型" in source` 猜测来源。
- 没有字段证明 `_post_chat()` 是否真的被调用。
- 模型只收到当前一句话，没有历史上下文。
- 模型返回纯文本时直接抛异常回退，用户看不到真实模型回复。

### 修改

- `agent.py`
  - 新增 `processing_source`、`response_source`、`llm_called`。
  - 只有 `_post_chat()` 成功返回后才标记 `llm`。
  - `_bounded_history()` 限制最近 8 条、每条 300 字。
  - 模型提示词要求延续上下文、禁止功能列表。
  - 普通聊天支持模型纯文本回复；任务/提醒仍走本地槽位校验。
  - 模型返回功能列表模板时替换为自然回复。
- `ui_admin.py`
  - 调试页显示处理来源、回复来源、是否实际调用模型。
  - 调试日志记录来源与工具执行状态。

### 验证

- `tests/test_v361_dialogue.py::test_llm_receives_bounded_history`：捕获实际发送的 messages，确认历史存在且有长度上限。
- `test_llm_failure_falls_back_to_local_rules`：连接失败 → `fallback`。
- `test_llm_prose_reply_is_used_for_general_chat`：纯文本回复 → `llm`。
- `test_no_llm_mark_without_real_call`：未授权 → `local_rule`。
- 真实 DeepSeek 连接测试：`CONNECTION_OK`；一次真实授权对话返回 `processing_source=llm`、`llm_called=True`。

## 4. 提醒任务误判 / 修改丢失上下文 / 确认不写库

### 现象与根因

| 现象 | 根因 |
|---|---|
| 普通聊天被误判为提醒 | 旧逻辑存在“日期/活动词即创建”的路径；虽然 V3.4 已有收紧，但自然问法仍不完整 |
| “我明天什么时候去散步？”不查询 | `REMINDER_QUERY_CUES` 没有“什么时候/几点”，活动词也未作为查询域 |
| “改成下午五点吧”落回普通聊天 | 修改解析要求文本含“提醒”，且没有“未保存草案”概念 |
| “确认”不会创建 | 文本确认没有接入执行；只有表单按钮会写入 |
| 修改可能创建新记录 | 修改草案没有 `reminder_id`，冲突面板需要人工再选 |

### 修改

- `logic.py`
  - 新增自然时间问法，支持“日期 + 活动 + 问句”。
  - 保留“提醒我……”创建优先。
- `agent.py`
  - `_detect_reminder_change()` 支持明确活动、生成 `reminder_id/source_reminder_id`。
  - `_detect_pending_draft_action()` 处理草案的“修改/确认/放弃”。
  - `confirm_pending_draft()` 是唯一对话确认写入口；更新必须带原提醒 ID。
  - 创建/修改话术由本地槽位生成，模型不得编造时间。
- `dialog.py`
  - 确认后实际调用 `create_reminder` / `update_reminder`。
  - 修改只更新原记录，不新增行。
  - 取消确认实际更新状态。
- `ui_common.py`
  - 文本确认与表单确认共用同一执行函数；确认后清空草案。

### 验证

`tests/test_v361_reminders_flow.py::test_create_edit_confirm_query_flow`：

```text
输入：明天下午三点提醒我去公园散步。
预期：create_reminder；数据库 0 条；回复“可以吗”
实际：通过

输入：改成下午五点吧。
预期：仍为同一草案，时间 17:00，数据库 0 条
实际：通过

输入：确认。
预期：实际写入 1 条，时间明天 17:00
实际：通过，reminder_id=1

输入：我明天什么时候去散步？
预期：query_reminder，返回数据库真实时间
实际：通过，回复“明天下午五点，您有‘散步’这条提醒。”
```

其他验证：

- `test_update_is_linked_to_original_reminder`：修改前后同一 ID，仍 1 条。
- `test_confirm_twice_does_not_duplicate`：重复确认仍 1 条。
- `test_ambiguous_update_asks_instead_of_guessing`：两条散步提醒时不猜测。
- `test_model_cannot_invent_reminder_time`：模型返回 23:00，最终草案时间不被采纳。
- `test_cancel_requires_confirmation_then_writes`：确认前状态不变，确认后“已取消”。

## 5. 外部工具误路由 / 虚构完成

### 根因

- `identify_external_tool()` 对“天气”等单词过宽，“今天天气真好”也会路由到未接通的天气工具。
- 工具返回 `unsupported`，但 UI 直接覆盖回复，缺少统一状态语义。
- 外部工具在注册表里是占位，但页面/回复没有统一说明。

### 修改

- `core/request_router.py`
  - 天气必须同时有领域词和请求/疑问标记；陈述句不路由。
  - 地图、豆包同样要求明确动作语义。
  - 未接通工具统一 `unsupported`，附带替代做法。
  - 返回 `executed` 字段。
- `core/dispatcher.py`
  - 校验 `success/failed/pending_user_action/launched_only/unsupported`。
  - `planned`/`unavailable` 直接 `unsupported`。
- `tools/base.py`
  - `ToolResult` 状态构造校验。
- `dialog.py`
  - 工具结果与最终回复绑定；只有 `success` 才能说完成。

### 验证

- `test_ordinary_sentence_with_weather_word_is_not_routed`： “今天天气真好”不路由。
- `test_clear_weather_request_is_routed_but_unavailable`：状态 `unsupported`、`executed=False`、不含“已经完成”。
- `test_map_request_is_honestly_unavailable`、`test_doubao_request_is_honestly_unavailable`。
- `test_external_tools_are_not_marked_tested`：外部工具全部 `unavailable`。
- `test_launched_only_is_not_reported_as_completed`。
- `test_tool_state_and_final_reply_are_consistent`。

## 6. 回复机械、反复介绍功能、乱称呼

### 根因

- `_local_plan()` 的 `general_chat` 兜底固定为功能列表。
- 默认 `elder_name` 固定“王奶奶”。
- 模型提示词没有明确禁止功能列表。

### 修改

- 新增 `_natural_general_reply()`：按问候、感谢、告别、天气陈述、吃饭、普通问题分别回应。
- 删除功能列表兜底。
- 默认称呼改为“您”；只有资料中填写姓名才使用姓名。
- 模型提示词明确“最多两三句、不要功能列表、不要每句称呼姓名”。
- 模型返回功能列表模板时本地替换。

### 验证

- `test_local_general_chat_has_no_feature_list`： “今天天气真好”回复自然且无功能列表。
- 全部 UI 测试通过，老人端不显示内部意图名。
- 真实 DeepSeek 授权对话返回自然回复：“我平时喜欢听些舒缓的老歌，您呢？”

## 7. 风险优先级

### 验证

- `test_risk_r4_always_precedes_llm`：R4 时 `_post_chat` 若被调用则测试失败；实际未被调用。
- `test_financial_fraud_is_r3_and_never_calls_llm`：R3 同样不调用模型。
- `test_r2_suspicion_keeps_risk_reply_over_emotion`：R2 不被情绪分支覆盖。
- `test_family_event_only_for_explicit_risk_levels`：普通聊天/查询不产生家属事件。

## 8. 遗留与未声称能力

- 天气、地图、豆包仍未接通真实接口，保持 `unavailable`。
- 家属通知仍为本地模拟，不发送真实短信/微信/电话。
- 没有新增系统级定时推送。
- 自动化测试不调用真实模型；真实连接与一次真实授权对话为手动验证，未把 Key 写入代码或测试。
