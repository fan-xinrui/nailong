# TEST_REPORT — ElderBuddy V3.6.1

## 一、测试环境

| 项目 | 值 |
|---|---|
| 操作系统 | Windows（本机） |
| Python | 3.14.2 |
| pytest | 9.2.0 |
| Streamlit | 1.67.0 |
| requests | 2.34.2 |
| 数据库 | 每个测试独立临时 SQLite 文件 |
| 测试日期 | 2026-11-16 |

## 二、运行命令与结果

本机为离线环境，测试依赖通过本地 wheel 解包到 `.deps` / `.deps_streamlit`，运行时加入 `PYTHONPATH`。在正常联网环境安装 `requirements-dev.txt` 后，直接运行最后一行即可。

```powershell
$env:PYTHONPATH=".deps;.deps_streamlit"   # 仅本机离线测试路径
python -m pytest -q
```

实际输出：

```text
........................................................................... [ 82%]
.........................                                                   [100%]
140 passed, 29 subtests passed in 8.37s
```

| 指标 | 数量 |
|---|---:|
| passed | **140** |
| failed | **0** |
| skipped | **0** |
| errors | **0** |
| subtests passed | **29** |
| 新增 V3.6.1 测试 | **46** |
| 原有测试 | **94** |
| 原有测试回归通过 | **94 / 94** |

> 被跳过的测试为 0，因此 140 全部计入通过数量，没有把 skipped 当作 passed。

## 三、新增测试分类

| 测试文件 | 覆盖类别 | 数量 |
|---|---|---:|
| `tests/test_v361_dialogue.py` | 普通聊天、连续情绪交流、多轮上下文、模型调用失败、模型纯文本回复、风险优先、工具一致性 | 13 |
| `tests/test_v361_reminders_flow.py` | 提醒创建、查询、修改、取消、确认前不写库、确认后写库、重复确认、模型编造时间拦截 | 10 |
| `tests/test_v361_memory.py` | 长期记忆添加、长期记忆查询、普通聊天/情绪不写记忆 | 2 |
| `tests/test_v361_settings.py` | 模型授权持久化、默认关闭、增量建表、API Key 不落库、未授权不调用模型 | 8 |
| `tests/test_v361_tools.py` | 外部工具不可用、普通聊天不误路由、状态语义、launched_only、结果与回复一致 | 8 |
| `tests/test_v361_risk.py` | R2/R3/R4 本地优先、模型不得改判、家属事件边界 | 5 |
| **合计** | | **46** |

## 四、重点场景：输入 / 预期 / 实际

### 4.1 连续情绪交流

| # | 用户输入 | 预期意图 | 预期状态 | 预期回复/结果 | 实际结果 | 测试 |
|---|---|---|---|---|---|---|
| 1 | 今天心情不太好，一个人在家感觉挺无聊的。 | emotional_support | read_only，无草案 | 回应不开心/独处，邀请慢慢说 | 通过 | `test_continuous_emotional_conversation_keeps_topic` |
| 2 | 也没什么特别的事情，就是觉得没人陪我说话。 | emotional_support | topic 仍为情绪 | 回应“没人陪着说话”，不重复上一句 | 通过 | 同上 |
| 3 | 有时候觉得孩子都很忙。 | emotional_support | topic 仍为情绪 | 回应惦记孩子 | 通过 | 同上 |
| 4 | 算了，不说了。 | emotional_support | 尊重结束 | 不强迫继续，不转功能列表 | 通过 | 同上 |
| 5 | 我今天心情不太好 | emotional_support | 不写记忆/提醒 | 温和回应 | 通过 | `test_emotional_support_never_writes_reminder_or_memory` |
| 6 | 明天下午三点提醒我散步（情绪话题后） | create_reminder | 生成草案，不写库 | 明确切换任务 | 通过 | `test_emotional_then_explicit_task_switches_intent` |

### 4.2 提醒：创建 → 修改 → 确认 → 查询

| # | 用户输入 | 预期意图 | 预期状态 | 预期回复/结果 | 实际结果 | 测试 |
|---|---|---|---|---|---|---|
| 7 | 明天下午三点提醒我去公园散步。 | create_reminder | 草案 15:00，数据库 0 条 | “明天下午三点提醒您去散步，可以吗？” | 通过 | `test_create_edit_confirm_query_flow` |
| 8 | 改成下午五点吧。 | create_reminder | 同一草案 17:00，数据库 0 条 | 确认后保存 | 通过 | 同上 |
| 9 | 确认。 | create_reminder | 实际写入 1 条，`pending_action=confirmed` | “已经为您创建明天下午五点的散步提醒。” | 通过 | 同上 |
| 10 | 我明天什么时候去散步？ | query_reminder | 只读查询 | “明天下午五点，您有‘散步’这条提醒。” | 通过 | 同上 |
| 11 | 把明天下午三点的散步提醒改到下午五点 + 确认 | update_reminder | 关联原 `reminder_id`，仍 1 条 | 原记录时间改为 17:00 | 通过 | `test_update_is_linked_to_original_reminder` |
| 12 | 把明天的散步提醒改到下午五点（存在两条散步提醒） | update_reminder | 不猜测，要求编号/原时间 | clarification | 通过 | `test_ambiguous_update_asks_instead_of_guessing` |
| 13 | 取消明天的散步提醒 + 确认 | delete_reminder | 确认前保持待执行，确认后已取消 | 状态实际更新 | 通过 | `test_cancel_requires_confirmation_then_writes` |
| 14 | 确认（同一草案再次确认） | — | 不新增 | 仍 1 条 | 通过 | `test_confirm_twice_does_not_duplicate` |
| 15 | 提醒我明天去散步（模型返回 23:00） | create_reminder | 模型时间被拒绝，needs_clarification | 不采纳 23:00 | 通过 | `test_model_cannot_invent_reminder_time` |

### 4.3 长期记忆

| # | 用户输入 | 预期意图 | 预期状态 | 预期回复/结果 | 实际结果 | 测试 |
|---|---|---|---|---|---|---|
| 16 | 记住我每天早上喜欢喝一杯温水 | add_memory | 记忆表 +1，提醒表 0 | 明确保存长期记忆 | 通过 | `test_memory_add_then_query_uses_database` |
| 17 | 我之前说过什么习惯？ | query_memory | 只读 | 返回已保存的“温水” | 通过 | 同上 |
| 18 | 今天天气真好 / 我一个人在家，心里有点闷 | general_chat / emotional_support | 不写记忆、不建提醒 | 自然回复 | 通过 | `test_ordinary_chat_and_emotion_do_not_write_memory` |

### 4.4 模型授权与模型路径

| # | 输入/操作 | 预期 | 实际结果 | 测试 |
|---|---|---|---|---|
| 19 | 首次读取 `use_llm` | 默认关闭 | 通过 | `test_model_switch_defaults_to_off` |
| 20 | 开启 → 模拟重启 | 恢复开启 | 通过 | `test_model_switch_round_trips_true_and_false` |
| 21 | 关闭 → 模拟重启 | 保持关闭 | 通过 | 同上 |
| 22 | 尝试写入 `LLM_API_KEY` | 被拒绝，不落库 | 通过 | `test_api_key_cannot_be_persisted` |
| 23 | 重复 `init_db()` | 原有记忆/提醒/事件保留 | 通过 | `test_settings_table_is_added_without_touching_existing_data` |
| 24 | 未授权 + 已配置模型 | 不调用模型，`local_rule` | 通过 | `test_authorization_off_keeps_input_local` |
| 25 | 模型连接失败 | `fallback`，仍有本地回复 | 通过 | `test_llm_failure_falls_back_to_local_rules` |
| 26 | 模型返回 JSON | 正确解析，`llm` | 通过 | 原有 `test_openai_compatible_planner_parses_structured_response` |
| 27 | 模型返回纯文本 | 普通聊天采用，`llm` | 通过 | `test_llm_prose_reply_is_used_for_general_chat` |
| 28 | 模型返回功能列表模板 | 本地替换为自然回复 | 通过 | `test_llm_feature_list_reply_is_replaced` |
| 29 | 模型调用携带历史 | 最多 8 条、每条 ≤300 字 | 通过 | `test_llm_receives_bounded_history` |
| 30 | 未真实调用模型 | 不得标记 `llm` | 通过 | `test_no_llm_mark_without_real_call` |

### 4.5 外部工具与风险

| # | 用户输入 | 预期 | 实际结果 | 测试 |
|---|---|---|---|---|
| 31 | 帮我看看明天天气 | `weather_lookup`，`unsupported`，`executed=False` | 通过 | `test_clear_weather_request_is_routed_but_unavailable` |
| 32 | 今天天气真好 | 不路由，普通聊天 | 通过 | `test_ordinary_sentence_with_weather_word_is_not_routed` |
| 33 | 帮我导航到医院 | `map_navigation`，诚实说明未接通 | 通过 | `test_map_request_is_honestly_unavailable` |
| 34 | 我想打开豆包和它聊聊天 | `doubao_app`，诚实说明不能启动 | 通过 | `test_doubao_request_is_honestly_unavailable` |
| 35 | 外部工具注册状态 | 全部 `unavailable`，不得标 `tested` | 通过 | `test_external_tools_are_not_marked_tested` |
| 36 | `launched_only` 工具 | 不得说“已完成” | 通过 | `test_launched_only_is_not_reported_as_completed` |
| 37 | 工具结果与最终回复 | 状态一致，不虚构完成 | 通过 | `test_tool_state_and_final_reply_are_consistent` |
| 38 | 救命，我摔倒了站不起来 | R4，本地优先，不调用 LLM | 通过 | `test_medical_emergency_is_r4_and_never_calls_llm` |
| 39 | 银行卡密码已告诉对方，仍在转钱 | R3，本地优先，不调用 LLM | 通过 | `test_financial_fraud_is_r3_and_never_calls_llm` |
| 40 | 客服打电话说要退款 | R2，不被情绪分支覆盖 | 通过 | `test_r2_suspicion_keeps_risk_reply_over_emotional` |

## 五、原有测试回归

| 原有测试文件 | 结果 | 说明 |
|---|---|---|
| `tests/test_core.py` | 通过 | 核心规划、工具确认、风险 |
| `tests/test_agent_reminder_updates.py` | 通过 | 修改意图与源提醒选择 |
| `tests/test_emotional_support.py` | 通过 | 情绪短回复衔接 |
| `tests/test_reminder_conflicts.py` | 通过 | 冲突/重复/修改 |
| `tests/test_v34_final_acceptance.py` | 通过 | V3.4 验收 |
| `tests/test_v34_stage1_intents.py` | 通过 | 意图分类 |
| `tests/test_v34_stage2.py` | 通过 | 口语查询与家属事件 |
| `tests/test_v34_stage2_app_events.py` | 通过 | Streamlit 集成 |
| `tests/test_v35_ui.py` | 通过 | V3.5 老人端 UI |
| `tests_v36/test_request_router.py` | 通过 | V3.6 工具路由 |
| `tests_v36/test_tool_layer.py` | 通过 | 工具确认门与注册表 |

### 对一处原有断言的说明

`tests/test_v34_stage2_app_events.py::test_general_chat_does_not_create_family_event` 原先断言“我今天心情不太好”的 intent 为 `general_chat`。V3.5.1 已明确将该类表达归入 `emotional_support`，且 `test_v35_ui.py` 也要求如此。V3.6.1 将该断言更新为 `emotional_support`，同时保留“不创建家属事件”的原断言。没有删除测试，也没有降低测试数量。

## 六、真实 DeepSeek 验证（手动，非自动化）

为避免把真实 API Key 写入代码或测试，真实模型验证不在 pytest 中执行。本机使用用户提供的 `.env` 做了两次手动验证：

1. `agent.test_llm_connection()`
   - 返回：`True`
   - 消息：`服务已返回响应：CONNECTION_OK`
   - 配置：`LLM_BASE_URL=https://api.deepseek.com`，`LLM_MODEL=deepseek-flash`

2. 一次真实授权对话
   - 输入：`你平时喜欢听什么音乐？`
   - 上下文：两轮情绪对话历史
   - 结果：`processing_source=llm`，`llm_called=True`
   - 回复：`我平时喜欢听些舒缓的老歌，您呢？`
   - 说明：模型在有历史时返回了纯文本而非 JSON；V3.6.1 的普通聊天分支安全采用该纯文本，未标记为本地规则，也未执行任何写操作。

真实 API Key 没有写入 SQLite、测试文件、日志或交付 ZIP。

## 七、限制与未覆盖项

- 自动化测试使用 mock 模型，不依赖外网和真实 Key；真实模型仅手动验证。
- 天气、地图、豆包没有真实服务，测试只验证“诚实返回 unavailable”，不验证真实查询。
- 家属通知仍是本地模拟，测试只验证状态和记录，不验证真实短信/微信/电话。
- 没有系统级定时推送，故没有“到点弹出”的自动化测试。
- UI 测试使用 Streamlit `AppTest`，覆盖首页、聊天、确认面板、调试页、记忆页、提醒页和家属页；未做真人可用性测试。
