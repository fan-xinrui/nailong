# ElderBuddy V3.6 技术改造起点（工具层骨架）

## 本次改造原则
- 保留 V3.5.1 的 Streamlit 页面、SQLite 数据和业务逻辑。
- 新增统一工具注册、调度和结果状态层，不直接替换原有 `agent.plan_request()` 与 UI 流程。
- 现有本地工具通过 `LegacyLocalAdapter` 接入；副作用工具仍要求明确确认。
- 天气、日历、地图和豆包目前只是未接通的注册占位项，不能在演示中描述为已连接。

## 新增结构
- `tools/base.py`：统一 `ToolSpec` 与 `ToolResult`。
- `tools/registry.py`：工具注册和元数据描述。
- `core/dispatcher.py`：统一调度、确认门、异常和状态返回。
- `tools/adapters/legacy_local.py`：复用 V3.5.1 原有白名单工具。
- `tools/adapters/placeholders.py`：外部接口未配置时明确返回 unsupported；设备跳转只生成客户端请求，不声称已完成。
- `tools/bootstrap.py`：建立首批注册表。
- `tests_v36/`：工具层基础测试。

## 还没有做的事
1. 还没有把老人端聊天主流程切换到新 Dispatcher。
2. 没有接入真实天气、日历、地图或豆包 API/深链接。
3. 没有增加 Android/iOS 客户端或设备端代理，因此服务器不能直接打开老人手机 App。
4. 还没有实现多用户账号、云端数据库、推送和生产级权限体系。

## 下一阶段
先把 UI 中原有 `execute_tool()` 调用逐项迁移到 Dispatcher，并对照原测试验证行为不回退；然后选择一个真实 API（优先天气）和一个设备端跳转（优先地图或豆包）做端到端验证。
