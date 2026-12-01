# ElderBuddy 全栈项目（老年人智能体）

基于调研《需求与竞品梳理》构建的全栈应用：**React 适老化前端 + FastAPI 后端 + MySQL 数据库 + 用户认证**。

## 功能对应调研需求

| 需求 | 实现 |
|---|---|
| 日常事务与提醒 | 对话生成提醒草案 → 用户确认 → 事务写库；支持增删改查 |
| 情绪支持与陪伴 | 对话接口识别情绪、陪伴回复（可接 LLM） |
| 从说出来到做下去 | "说出来→草案→确认→提醒→随访状态"闭环 |
| 信息隐私与记忆授权 | 记忆查看/删除写审计；老人授权决定家属可见范围 |
| 数字使用门槛 | 大字、高对比、语音输入、一屏一事 |
| 家属协同 | 家属端仅能看被明确授权的内容，越权 403 |
| 紧急与安全 | 预留 risk_events 扩展 |
| 服务连续性 | 用户/会话/记忆按 user_id 隔离，便于长期跟进 |

竞品对照中普遍缺失的"跨会话记忆 + 家属授权 + 适老化界面 + 提醒闭环"四件事，本项目都做了实现。

## 技术栈

- **前端**：React 18 + TypeScript + Vite（语音输入用 Web Speech API）
- **后端**：FastAPI + SQLAlchemy 2.0 + Pydantic 2
- **认证**：账号密码 + bcrypt 哈希 + JWT（access/refresh 轮换）+ RBAC 三角色（elder/family/admin）
- **数据库**：生产 MySQL 8，本地/测试 SQLite（改一行配置即可切换）
- **部署**：Docker Compose 一键起 MySQL

## 目录结构

```
fullstack/
├── backend/
│   ├── elderbuddy_api/        # 后端包
│   │   ├── main.py            # 应用入口、中间件、统一错误
│   │   ├── config.py          # 配置（读 .env）
│   │   ├── database.py        # SQLAlchemy engine/session
│   │   ├── models.py          # ORM 模型（用户/提醒/记忆/授权/审计…）
│   │   ├── schemas.py         # Pydantic 校验
│   │   ├── security.py        # 密码哈希 + JWT
│   │   ├── deps.py            # 认证/角色依赖注入
│   │   └── routers/           # auth / reminders / memories / family / chat
│   ├── tests/                 # pytest 测试
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/                   # React 页面与组件
├── deploy/
│   ├── docker-compose.yml     # MySQL 8
│   └── init.sql
└── README.md
```

## 快速启动（本地，无需 MySQL/Docker）

后端（默认已配置 SQLite）：

```bash
cd backend
pip install -r requirements.txt
uvicorn elderbuddy_api.main:app --host 127.0.0.1 --port 8765
```

前端：

```bash
cd frontend
npm install
npm run dev
```

浏览器打开 `http://localhost:5173`，注册一个"我是老人"账号即可体验。

## 切换到 MySQL

1. 安装 Docker，在 `deploy/` 目录执行 `docker compose up -d`（MySQL 8 监听 3306）
2. 把 `backend/.env` 的 `DATABASE_URL` 改为：

```
DATABASE_URL=mysql+pymysql://elderbuddy:elderbuddy_pwd@127.0.0.1:3306/elderbuddy?charset=utf8mb4
```

3. 重启后端即可，表结构会自动创建（SQLAlchemy `create_all`）

## API 一览

完整接口见 `http://127.0.0.1:8765/docs`（Swagger 自动生成）。

| 模块 | 接口 |
|---|---|
| 认证 | `/api/v1/auth/{register,login,refresh,logout,me}` |
| 提醒 | `/api/v1/reminders`（GET/POST）、`/api/v1/reminders/confirm`、`/{id}`（PATCH/DELETE） |
| 记忆 | `/api/v1/memories`（GET/POST）、`/memories/{id}`（DELETE） |
| 授权 | `/api/v1/memories/grants`（GET/POST）、`/grants/{id}`（DELETE） |
| 家属 | `/api/v1/family/elders/{phone}/memories`、`/reminders` |
| 对话 | `/api/v1/chat` |
| 健康 | `/health` |

## 测试

```bash
cd backend
pytest -q -c pytest.ini
```

当前 6 个测试全部通过，覆盖：注册登录刷新退出、提醒增删改、对话草案确认写库（防重复）、记忆授权、家属越权防护、角色守卫。

## 安全说明

- 密码用 bcrypt 哈希，绝不存明文
- JWT 含 access/refresh 双令牌，refresh 轮换防盗用
- `SECRET_KEY` 生产环境务必改为随机值（`python -c "import secrets;print(secrets.token_urlsafe(48))"`）
- 所有业务查询强制带 `user_id`，家属访问需授权校验，越权返回 403
- 敏感操作（查看/删除记忆、授权、家属查看）全部写审计日志
