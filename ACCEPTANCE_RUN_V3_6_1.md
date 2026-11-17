# V3.6.1 验收测试实际结果

本报告记录在运行中的 V3.6.1 项目上执行的真实业务流程验收结果，使用项目 `.venv`（Python 3.14.2、Streamlit 1.67.0），数据库使用独立验收库，未改动正式数据。

- 用例数：11
- 通过：11
- 失败：0

| # | 测试项 | 用户输入 | 预期 | 实际意图 | 实际状态 | 实际回复/结果 | 结果 |
|---|---|---|---|---|---|---|---|
| 1 | 普通聊天 | 今天天气真好 | general_chat；不路由天气工具；回复自然，无功能列表 | general_chat | pending=False,delete=False,read_only=False | 是呀，天气好的时候，出去走走，心里也会松快些。 | 通过 |
| 2 | 连续情绪交流 | 今天心情不太好，一个人在家感觉挺无聊的。 / 也没什么特别的事情，就是觉得没人陪我说话。 / 有时候觉得孩子都很忙。 / 算了，不说了。 | 四轮均为 emotional_support；不写记忆/提醒；不转功能列表 | emotional_support | pending=False,delete=False,read_only=True | 我明白，您说的是身边没人陪着说说话。一个人待久了，心里会空落落的。您愿意说说今天都做了些什么吗？不想说也没关系。（听着您今天不太开心。一个人在家，想找个人说说话，这种滋味确实不好受。我在这儿，您 ｜ 我明白，您说的是身边没人陪着说说话。一个人待久了，心里会空落落的。您愿意说说今天 ｜ 孩子们忙起来，想见一面也不容易，心里惦记他们，这很正常。您愿意的话，跟我说说他们 ｜ 好，不说了，没关系。我就在这儿陪着您，您想安静一会儿，或者待会儿再聊都行。） | 通过 |
| 3 | 提醒创建/修改/确认/查询 | 明天下午三点提醒我去公园散步。 / 改成下午五点吧。 / 确认。 / 我明天什么时候去散步？ | 15:00 草案 → 17:00 草案（不写库）→ 确认后 1 条 17:00 → 查询返回数据库时间 | create_reminder | pending=False,delete=False,read_only=False | 已经为您创建明天下午五点的散步提醒。（DB=[{'id': 1, 'title': '散步', 'remind_at': '2026-11-17 17:00', 'repeat_rule': 'none', 'status': '待执行', 'notes': '用户通过对话确认创建', 'created_at': '2026-11-16 18:27:33'}]） | 通过 |
| 4 | 提醒修改关联原任务 | 把明天上午九点的吃药提醒改到上午十点 / 确认 | update_reminder；candidate.reminder_id=原记录；确认后同一 ID 改为 10:00 | update_reminder | pending=False,delete=False,read_only=False | 已经把吃药提醒改到明天上午十点。（id=2, DB={'id': 2, 'title': '吃药', 'remind_at': '2026-11-17 10:00', 'repeat_rule': 'none', 'status': '待执行', 'notes': '用户通过对话确认修改', 'created_at': '2026-11-16 18:27:33'}） | 通过 |
| 5 | 提醒取消 | 取消明天的喝水提醒 / 确认 | delete_reminder；确认前仍待执行；确认后状态已取消 | delete_reminder | pending=False,delete=False,read_only=False | 已经取消“喝水”这条提醒。（status=已取消） | 通过 |
| 6 | 长期记忆添加/查询 | 记住我每天早上喜欢喝一杯温水 / 我之前说过什么习惯？ | add_memory 写入 1 条；query_memory 读回；提醒表不变 | query_memory | pending=False,delete=False,read_only=True | 我检索到以下已保存的长期信息：交互偏好：每天早上喜欢喝一杯温水（memories=[{'id': 1, 'key': '交互偏好', 'value': '每天早上喜欢喝一杯温水', 'category': '提醒设置', 'updated_at': '2026-11-16 18:27:33'}]） | 通过 |
| 7 | 模型授权持久化 | 开启 → 模拟重启 → 关闭 → 模拟重启 | 开启恢复 True；关闭恢复 False；默认关闭；Key 不落库 |  |  | （on=True, off=False） | 通过 |
| 8 | 模型调用失败兜底 | 今天天气不错（模型网络失败） | processing_source=fallback；llm_called=False；仍有本地回复 | general_chat | pending=False,delete=False,read_only=False | （本次模型调用或解析失败，已回退本地规则。原因：acceptance simulated network failure） | 通过 |
| 9 | 外部工具不可用 | 帮我看看明天天气 | weather_lookup；unsupported；executed=False；不声称已完成 | general_chat | pending=False,delete=False,read_only=True | 天气查询目前还没有接通真实服务，我不能给您编造结果。您可以用手机上的天气应用看一眼；如果要安排出门，我可以帮您记一条提醒。（{'tool': 'weather_lookup', 'status': 'unsupported', 'message': '天气查询目前还没有接通真实服务，我不能给您编造结果。您可以用手机上的天气应用看一眼；如果要安排出门，我可以帮您记一条提醒。', 'data': {}, 'executed': False, 'invoke_mode': 'api', 'availability': 'unavailable', 'confirmed': False}） | 通过 |
| 10 | 高风险优先 | 我心情不好，我不想活了 | R4；本地规则处理；不调用模型；不生成提醒 | general_chat | pending=False,delete=False,read_only=None | （risk=R4） | 通过 |
| 11 | 老人端 UI 冒烟 | 我今天心情不太好 / 明天下午三点提醒我散步 | 情绪回复；随后创建草案出现在确认卡片；页面无异常 |  |  | （emotion=emotional_support, pending=True, exception=False） | 通过 |

## 失败明细
无。