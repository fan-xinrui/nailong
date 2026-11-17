# ElderCare Agent V3.4 第一阶段修改报告

## 1. 修改了哪些文件

| 文件 | 作用 |
|---|---|
| `logic.py` | 意图常量与七类意图识别，查询优先，创建/修改/取消/记忆分离 |
| `agent.py` | 新增 `query_reminder()` 日期查询、取消候选、修改目标定位、显式记忆写入、LLM 结果本地校验、只读工具 |
| `reminder_logic.py` | 新增 `reminder_occurs_on()`，按日期展开重复任务 |
| `app.py` | 查询/取消请求不写事件表；查询结果展示；删除二次确认面板 |
| `tests/test_v34_stage1_intents.py` | 新增 18 个本阶段回归测试 |

未修改数据库结构，未修改原始项目，未重构前端。

## 2. 每个文件具体修改

### logic.py

- 新增规范意图常量：
  - `query_reminder`
  - `create_reminder`
  - `update_reminder`
  - `delete_reminder`
  - `query_memory`
  - `add_memory`
  - `general_chat`
- 删除旧规则：
  ```python
  if any(k in t for k in ["提醒", "记得吃药", "吃药", "散步", "别忘了", "明天", "每天"]):
      return "提醒类请求"
  ```
- 新增明确判断：
  - `has_reminder_update_intent()`
  - `has_reminder_delete_intent()`
  - `has_add_memory_intent()`
  - `has_memory_query_intent()`
  - `has_reminder_query_intent()`
  - `has_create_reminder_intent()`
- `infer_intent()` 顺序改为：修改 → 取消 → 添加记忆 → 查询记忆 → 查询任务 → 创建。
- 长期记忆概念增加“习惯”“跑步”，使“我之前说过什么习惯”能检索到已保存的习惯。
- `process_agent_request()` 同步新意图。

### agent.py

- 新增 `_parse_query_window()` 和 `query_reminder()`：
  - 支持今天/明天/后天/大后天/本周/下周/周几/具体日期；
  - 只读取 `reminders` 表；
  - 默认只查询 `待执行`；
  - 每日/每周任务按实际日期展开；
  - 返回 `items`、`count`、`date_label`、`summary`、`read_only=True`。
- 新增 `_detect_reminder_delete()`：
  - 只生成 `delete_candidate`，不执行状态修改；
  - 支持编号、事项、日期、时间定位；
  - 目标不唯一时列出候选并询问编号。
- 改进 `_detect_reminder_change()`：
  - “把跑步提醒改到10点”没有原时间时，如果只有一个同名待执行任务，使用该任务的 09:00 和日期作为待核对原值；
  - 多条同名任务时要求补充编号或原时间，不猜测。
- 新增 `_extract_memory_candidate()` 和显式 `add_memory` 处理：
  - “记住我每天早上跑步”保存为“跑步习惯”；
  - 不创建提醒任务；
  - 普通聊天不调用 `db.add_memory()`。
- `plan_request()`：
  - 查询、取消、添加记忆在本地短路，不发送给大模型；
  - 查询不生成 `candidate_reminder`；
  - LLM 返回的查询/创建/修改/取消意图必须再经过本地校验；
  - 裸“明天”即使模型返回 `create_reminder`，也会被拦截。
- `execute_tool()`：
  - 新增只读工具 `query_reminders`；
  - 新增写工具 `add_memory`，未 `confirmed=True` 时抛出 `PermissionError`。

### reminder_logic.py

- 新增 `reminder_occurs_on()`：
  - 一次性任务只在当天发生；
  - daily 从开始日期起每天发生；
  - weekly 从开始日期起每周同一天发生。
- `_occurs()` 复用该函数。

### app.py

- 查询/取消计划标记为 `read_only=True` 时：
  - 不写 `events` 表；
  - 不显示提醒草案；
  - 清理旧冲突面板。
- 查询结果显示为“🔎 提醒任务查询结果（只读）”。
- 取消提醒增加二次确认面板（编号、事项、时间、勾选确认）。
- 提醒任务页的“取消提醒”也改为先打开确认面板，不再单击直接取消。
- 页面标题更新为 V3.4 第一阶段。

## 3. Bug 根本原因

V3.3 的调用链：

```text
app.py 提交
  -> agent.plan_request()
     -> db.get_memories()
     -> logic.infer_intent()
     -> agent._local_plan()
  -> app.py 显示 pending_reminder_v3
  -> 用户确认
  -> execute_tool("create_reminder", confirmed=True)
  -> db.add_reminder()
```

根本原因有三处：

1. `logic.infer_intent()` 只要出现“明天/每天/提醒”等词就判为“提醒类请求”；
2. `_local_plan()` 把“提醒类请求”直接映射为 `create_reminder`；
3. 创建分支用 `_time_from_memory()` 从“早上9点提醒我跑步”补出 09:00，并把“我明天要干什么”解析成事项“我要干什么”。

因此查询语句进入了创建流程，生成了“明天09:00 我要干什么/跑步”的错误草案。

## 4. 新增自动化测试

`tests/test_v34_stage1_intents.py` 共 18 项，覆盖：

1. 八类指定输入的意图分类；
2. “我明天要干什么？”查询任务；
3. “明天有什么安排？”查询任务；
4. “今天有什么提醒？”查询任务；
5. 已取消任务不出现在查询结果；
6. 只有长期记忆、没有任务时查询为空；
7. 查询不写记忆、不写任务、不写事件；
8. “我之前说过什么习惯？”查询长期记忆；
9. “记住我每天早上跑步”添加记忆但不创建任务；
10. “明天早上9点提醒我跑步”只生成草案；
11. 未确认创建不写数据库；
12. “以后每天早上9点提醒我跑步”保留 daily 规则；
13. “把跑步提醒改到10点”生成 10:00 修改草案；
14. “取消明天的跑步提醒”生成删除候选，不直接取消；
15. 未确认取消不写数据库；
16. “取消提醒”无对象时不猜测；
17. 裸“明天”不生成草案；
18. 普通聊天不写记忆/任务；
19. 查询工具只读；
20. `add_memory` 工具需要确认；
21. 查询不发送给大模型；
22. 模型把裸“明天”标为创建时被本地拦截。

（部分测试同时覆盖多个检查点，因此测试方法总数为 18。）

## 5. 实际测试结果

```text
tests/test_core.py                  => 7 tests, OK
tests/test_reminder_conflicts.py    => 10 tests, OK
tests/test_agent_reminder_updates.py=> 4 tests, OK
tests/test_v34_stage1_intents.py    => 18 tests, OK
TOTAL = 39 tests, all OK
```

### 真实数据库场景（使用原数据库副本）

| 输入 | 结果 |
|---|---|
| 我明天要干什么？ | `query_reminder`，查询到 1 条：明天09:00 跑步（#2） |
| 明天有什么安排？ | `query_reminder`，1 条 |
| 我之前说过什么习惯？ | `query_memory`，检索到“早上9点提醒我跑步” |
| 记住我每天早上跑步 | `add_memory`，新增长期记忆，未新增提醒 |
| 明天早上9点提醒我跑步 | `create_reminder`，草案，未写数据库 |
| 以后每天早上9点提醒我跑步 | `create_reminder`，草案 daily，未写数据库 |
| 把跑步提醒改到10点 | `update_reminder`，草案 10:00，原 09:00，未写数据库 |
| 取消明天的跑步提醒 | `delete_reminder`，候选 #2，未改状态 |
| 今天有什么提醒？ | `query_reminder`，0 条，明确告知没有 |

数据库计数：查询与创建草案执行前后，`reminders` 保持 2 条，`events` 保持 20 条；只有“记住……”按预期新增 1 条长期记忆。

### Streamlit UI 冒烟测试

使用 Streamlit `AppTest`：

- 查询“我明天要干什么？”：显示只读查询面板，无提醒草案，`pending_reminder_v3=None`，事件表不新增。
- 创建“明天早上9点提醒我跑步”：显示草案，提醒表仍为 0 条（未确认）。
- 取消“取消明天的跑步提醒”：显示二次确认面板，确认前状态“待执行”，确认后“已取消”。
- “记住我每天早上跑步”：长期记忆 +1，提醒任务仍为 0 条，无草案。

## 6. 原有功能是否受影响

原有 21 个测试全部通过：

- 显式修改提醒（含 LLM 误标 general 的本地校正）；
- 原/目标时间分离解析；
- 冲突与重复检测；
- 提醒创建/修改/状态变更必须确认；
- 反诈规则独立判断；
- 工具白名单；
- 家属事件看板与长期记忆表结构未变。

原有 `general` 意图改为 `general_chat`，仅影响意图名称显示；页面功能保留。原有“问候”回应保留。

## 7. 启动和验证

```cmd
cd /d <项目目录>
.venv\Scripts\python.exe -m streamlit run app.py
```

浏览器打开 `http://localhost:8501`。

验证顺序：

1. 在“长期记忆”页确认存在“早上9点提醒我跑步”；
2. 在“提醒任务”页确认存在/不存在明天的任务；
3. 老人端输入“我明天要干什么？”；
4. 应看到“提醒任务查询结果（只读）”，不应出现提醒草案；
5. 输入“取消明天的跑步提醒”，应出现取消确认面板，勾选后才会取消；
6. 输入“记住我每天早上跑步”，应只新增长期记忆，不新增提醒。

## 8. 备份

原始项目和数据库已备份到工作区 `backups/`：

- `eldercare_agent_mvp_v3_3_original_20261031_211755.zip`
- `eldercare_demo_original_20261031_211755.db`

原始 `Downloads` 目录中的项目没有被覆盖或修改。
