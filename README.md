# Agent Dashboard

Agent 运行控制台 — 实时监控 AI Agent 开发进度、状态判定、一键触发任务。

## 功能

- **实时状态监控**: WebSocket 推送，自动刷新，无需手动刷新页面
- **运行时状态判定**: 自动识别 supervisor/builder/verifier/diagnostician/archivist 是否在运行
- **M2/M3 Gate 判定**: 综合读取 CHECKPOINT、HANDOFF、verifier-report 等 7 个文件，精确判断 M2 是否通过、M3 是否可进入
- **一键控制**: 启动 Runtime / 继续托管 / 运行各 Worker / 目标进入 M3
- **报告查看**: 关键报告快捷入口，支持复制内容
- **实时日志**: 按 Worker 筛选，自动滚动
- **执行历史**: 每次按钮触发记录
- **告警系统**: 进程卡住、M2 阻塞、阶段显示错误等告警

## 技术栈

- **Backend**: FastAPI + SQLite WAL + WebSocket
- **Frontend**: React + Vite
- **Security**: 本地 token 认证，日志脱敏（sk-*/Bearer/API_KEY/password）

## 快速启动

```bash
cd /home/carry/agent-dashboard

# 安装依赖
pip install -r requirements.txt

# 构建前端
cd frontend && npm install && npm run build && cd ..

# 启动
./start.sh
```

打开 http://127.0.0.1:8765

## 停止

按 `Ctrl+C`

## 项目结构

```
agent-dashboard/
├── projects.yaml          # 项目配置
├── requirements.txt       # Python 依赖
├── start.sh               # 启动脚本
├── backend/
│   └── app/
│       ├── main.py        # FastAPI 入口 + API 路由
│       ├── config.py      # 配置加载
│       ├── models.py      # 数据模型
│       ├── db.py          # SQLite 数据库
│       ├── security.py    # 脱敏/认证/命令白名单
│       ├── collector.py   # 状态采集 + 运行时决策引擎
│       └── ws_manager.py  # WebSocket 管理
├── frontend/
│   ├── dist/              # 构建产物
│   └── src/
│       ├── App.tsx        # 路由布局
│       ├── api.ts         # API 客户端
│       └── pages/         # 各页面组件
├── tests/
│   └── test_smoke.py      # 冒烟测试 (34 个)
└── data/
    └── dashboard.db       # SQLite 数据库
```

## API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /api/overview | 总览数据 |
| GET | /api/project/{id} | 项目详情 |
| GET | /api/project/{id}/workers | Worker 列表 |
| GET | /api/project/{id}/logs | 日志 |
| GET | /api/project/{id}/reports | 报告列表 |
| GET | /api/project/{id}/runtime-decision | 运行时决策 |
| GET | /api/project/{id}/latest-reports | 关键报告摘要 |
| GET | /api/project/{id}/activity | 最近活动 |
| GET | /api/gpu | GPU 信息 |
| GET | /api/file-changes | 文件变更 |
| GET | /api/timeline-entries | 执行历史 |
| GET | /api/alerts | 告警 |
| POST | /api/control/run-worker | 运行 Worker |
| POST | /api/control/continue | 继续托管 |
| POST | /api/control/start-runtime | 启动 Runtime |
| POST | /api/control/enter-m3-target | 目标进入 M3 |
| POST | /api/control/stop-active-worker | 停止 Worker |

## 安全

- 所有输出经过脱敏（sk-*, Bearer, token, API_KEY, password）
- 不读取 .env
- 命令白名单：只允许 orchestrator 脚本命令
- prompt_file 路径校验：禁止路径穿越，只允许 .agent/ 子目录
- 默认只监听 127.0.0.1

## 测试

```bash
# 运行测试（需要 server 运行）
.venv/bin/python tests/test_smoke.py
```

## 状态判定规则

| 条件 | runtime_state |
|------|---------------|
| tmux session 不存在 | STOPPED |
| ps 有 hermes + supervisor | RUNNING_SUPERVISOR |
| ps 有 hermes + builder | RUNNING_BUILDER |
| ps 有 hermes + verifier | RUNNING_VERIFIER |
| ps 有 hermes + diagnostician | RUNNING_DIAGNOSTICIAN |
| ps 有 hermes + archivist | RUNNING_ARCHIVIST |
| tmux 在但无 worker | READY_IDLE |
| 进程在但日志 10 分钟未更新 | ERROR_STUCK |
| M2 未通过且无 worker | BLOCKED_BY_M2 |
| M2 已通过且无 worker | M3_ALLOWED |
