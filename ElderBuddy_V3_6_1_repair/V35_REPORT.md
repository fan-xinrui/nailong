# V3.5 第三阶段交付报告

## 1. 版本保护与目录

### V3.4 备份

- 项目：`../backups/eldercare_agent_mvp_v3_4_final_20261101_162117.zip`
- 数据库：`../backups/eldercare_demo_v3_4_final_20261101_162117.db`
- V3.4 原目录：`../eldercare_agent_mvp_v3_4_stage1`

V3.4 目录和数据库没有被 V3.5 覆盖。

### V3.5 目录

```text
eldercare_agent_mvp_v3_5/
├── app.py
├── app_pages/
│   ├── elder.py
│   ├── family.py
│   ├── memory.py
│   ├── reminders.py
│   ├── debug.py
│   └── settings.py
├── ui_common.py
├── ui_admin.py
├── logic.py
├── agent.py
├── db.py
├── reminder_logic.py
├── .streamlit/config.toml
├── tests/
├── docs/screenshots/
├── eldercare_demo.db
└── run_app.bat
```

## 2. 老人端改版

### 实际页面

![老人端首页](docs/screenshots/v35_home.png)

- 顶部温暖问候：下午好，王奶奶。
- 今日提醒摘要。
- 四个大号常用入口：
  1. 今天有什么安排？
  2. 帮我设置提醒。
  3. 我想聊聊天。
  4. 帮我看看这条信息是否可疑。
- 底部固定大输入框。
- 没有语音按钮。
- 老人端不显示内部意图名。

### 实际风险对话

![老人端风险对话](docs/screenshots/v35_risk_chat.png)

R3 使用“风险很高：请先停下来”，正文直接给出停止转账、保护验证码/银行卡密码、联系银行官方渠道、报警/挂失等建议。

### 情绪关怀

输入：

```text
我今天心情不太好，最近感觉有点累。
```

实际回复：

```text
王奶奶，最近辛苦了。今天是不是遇到了什么不顺心的事？如果愿意，可以慢慢跟我说说。
```

- 不进行心理诊断；
- 不写长期记忆；
- 不创建提醒；
- 不写家属事件。

### 自伤/伤人安全机制

新增独立安全关键词，明确表达“不想活、想死、自杀、伤害自己、伤害别人、杀了他、杀了她、同归于尽”等进入 R4 安全处理，不受情绪关怀分支影响。不会自动呼叫急救，仍只是本地提示和本地事件记录。

## 3. 家属端优化

![家属端](docs/screenshots/v35_family.png)

- 指标：待关注事件、R2/R3/R4 数量。
- 风险等级/状态筛选。
- 每条事件保留：老人输入、风险证据、建议措施、触发动作、处理状态。
- 明确标注“本地模拟”，不会声称发送了真实短信、微信或电话。
- 不扩大数据共享范围；授权状态仍由设置页控制。
- 历史 R1 事件仍保留在数据库中，但不显示。

## 4. 独立系统调试页

![系统调试](docs/screenshots/v35_debug.png)

包含：

- Agent 任务规划；
- 意图识别结果；
- 规划来源；
- 本次处理轨迹；
- 长期记忆检索详情；
- 风险规则匹配详情；
- 模型调用和异常说明；
- 数据表概览；
- 最近调试日志和下载。

这些信息从老人端隐藏，但没有删除。

## 5. 新旧界面对比

### V3.4 老人端

![V3.4 老人端](docs/screenshots/v34_home.png)

### 差异

| 项目 | V3.4 | V3.5 |
|---|---|---|
| 输入方式 | 文本域 + 提交按钮 | 大字号聊天输入框 |
| 常用入口 | 无 | 4 个大号入口 |
| 对话上下文 | 单次结果 | 保留聊天历史 |
| 技术细节 | 老人端直接显示 | 迁移到独立调试页 |
| 风险提示 | 普通提示框 | R2/R3/R4 分级安全卡片 |
| 家属端 | 简单事件列表 | 指标/筛选/完整证据/模拟标识 |
| 设置 | 侧边栏混杂 | 独立设置与隐私页 |
| 主题 | 默认白底 | 暖色、大字号、圆角主题 |

## 6. 修改文件

| 文件 | 说明 |
|---|---|
| `app.py` | 改为 `st.navigation` 入口，6 个独立页面 |
| `app_pages/elder.py` | 老人端首页 |
| `app_pages/family.py` | 家属端 |
| `app_pages/memory.py` | 长期记忆 |
| `app_pages/reminders.py` | 提醒任务 |
| `app_pages/debug.py` | 系统调试 |
| `app_pages/settings.py` | 设置与隐私 |
| `ui_common.py` | 聊天、常用入口、今日摘要、草案、冲突、取消确认 |
| `ui_admin.py` | 家属/记忆/提醒/调试/设置页面 |
| `logic.py` | 增加情绪/自伤安全规则；原 R1-R4 规则保留 |
| `agent.py` | 本地回退增加温和情绪回应 |
| `.streamlit/config.toml` | 适老化主题 |
| `tests/test_v35_ui.py` | 新增 14 项 UI 测试 |
| `docs/screenshots/` | 实际页面截图 |
| `README.md` | V3.5 使用说明 |

`db.py` 和 `reminder_logic.py` 未修改；数据库表结构未变。

## 7. 自动化测试

### 原 64 项

- 后端 56 项完全保留；
- 8 项 Streamlit 事件测试因老人端从“文本域/按钮”改为“聊天输入”而更新了 AppTest 选择器，断言内容不变；
- 全部通过。

### V3.5 新增

`tests/test_v35_ui.py` 共 14 项：

1. 首页问候/摘要/四个入口；
2. 情绪关怀且无写入；
3. 快捷查询；
4. 创建草案不写库；
5. 查询无草案；
6. 调试页保留隐藏细节；
7. 家属端 R3 与模拟标识；
8. R4 安全不被情绪分支吞掉；
9. 记忆/提醒页可打开；
10. 记忆新增/删除；
11. 创建确认后写库一次；
12. 修改确认后改时间；
13. 取消确认后改状态；
14. 老人端不暴露内部风险等级/意图。

### 实际运行

```text
tests/test_core.py                     7 tests  OK
tests/test_reminder_conflicts.py       10 tests OK
tests/test_agent_reminder_updates.py   4 tests  OK
tests/test_v34_stage1_intents.py       18 tests OK
tests/test_v34_stage2.py               8 tests  OK
tests/test_v34_stage2_app_events.py    8 tests  OK
tests/test_v34_final_acceptance.py     9 tests  OK
tests/test_v35_ui.py                   14 tests OK
TOTAL = 78 tests, 78 passed, 0 failed
```

## 8. 启动

```powershell
cd C:\Users\lenovo\Documents\deepseek-harness\default-workspace\eldercare_agent_mvp_v3_5
.\run_app.bat
```

或：

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

打开 `http://localhost:8501`。

## 9. 功能状态

### 已实现

- 老人端聊天、快捷入口、今日摘要、情绪关怀。
- 提醒创建/查询/修改/取消及确认流程。
- 长期记忆、提醒任务页面。
- 家属端风险事件、授权、状态更新。
- 独立调试页。
- 模型 API 配置与连接测试。
- SQLite 持久化，历史数据保留。

### 本地模拟

- 家属通知摘要/状态；
- 风险提示和 R4 安全提示；
- 大模型可选规划；
- 本地 SQLite 存储。

### 尚未接入

- 真实短信、微信、电话、急救、银行、公安系统；
- 系统级定时通知；
- 语音/方言识别与语音按钮；
- 多用户账号和云端同步。

## 10. 数据库与历史数据

- 未修改表结构；
- 未删除历史提醒/记忆/事件；
- V3.5 使用 V3.4 数据库副本；
- V3.4 原始数据库单独保留；
- 家属端历史 R1 事件仍存在但不显示。

本阶段完成后暂停，不进入第四阶段。
