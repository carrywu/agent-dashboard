# Agent Dashboard v1 控制台交付报告

日期: 2026-05-03

## 1. 本轮修改文件清单

### 后端
- `backend/app/main.py` — 增加 `prompt_file` 路径穿越校验（禁止 `..`、只允许 `.agent/` 子目录、禁止 `.env`/`.key`/`.pem`/`secret`/`password`）

### 前端
- `frontend/src/pages/Overview.tsx` — 重写为双卡片布局：
  - 行测系统卡片：完整状态 badge、explanation_zh、M 阶段详情、所有控制按钮（启动 Runtime / 继续托管 / 目标进入 M3 / 运行 Supervisor / 运行诊断 / 运行开发 / 运行验收 / 运行归档 / 复制续跑提示词 / 打开最新报告 / 停止当前 Worker）
  - 人脸系统卡片：任务类型、Tmux Session、GPU 信息、显存、隐私状态、启动 Runtime / 查看报告按钮
  - 按钮规则：Builder/Verifier 检查前置报告是否存在，不存在时黄色提醒二次确认
  - M3 按钮：m3_allowed=false 时显示"目标进入 M3（先修 M2）"，点击后运行 gated prompt
- `frontend/src/pages/Logs.tsx` — 增加日志文件选择下拉（可选特定日志文件或查看全部）
- `frontend/src/pages/Reports.tsx` — 增加关键报告快捷入口（CHECKPOINT/HANDOFF/RESUME_PROMPT/final-report/verifier-report/builder-report/diagnosis-report/M2_CONTINUATION_FIX_REPORT/before-after-comparison-v2）、复制内容按钮、按时间/名称排序

### 测试
- `tests/test_smoke.py` — 从 15 个扩展到 19 个 unit test，新增：
  - prompt_file 路径验证（允许路径、路径穿越拒绝、.env 封锁）
  - M2 block reasons 非空验证
  - explanation_zh 全项目非空验证
  - file-changes 不含 .env 验证

## 2. 新增 API 清单

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /api/gpu | GPU 信息（AMD rocm-smi / sysfs / radeontop） |
| GET | /api/file-changes | 近 100 条文件变更摘要（report/log/debug/checkpoint） |
| GET | /api/project/{id}/runtime-decision | 完整运行时决策（state/stage/gate/reasons/explanation_zh） |
| GET | /api/project/{id}/latest-reports | 关键报告摘要 |
| GET | /api/project/{id}/activity | 最近活动信息 |
| POST | /api/control/continue | 继续托管 |
| POST | /api/control/start-runtime | 启动 Runtime |
| POST | /api/control/enter-m3-target | 目标进入 M3（M2 未过时仅生成 gated prompt） |
| POST | /api/control/stop-active-worker | 停止当前 Worker（需 confirm=true） |
| GET | /api/timeline-entries | 执行历史 |

## 3. 新增前端页面/按钮

### Overview（总览）
- 行测系统卡片：11 个控制按钮
  - 刷新 / 启动 Runtime / 继续托管 / 目标进入 M3
  - 运行 Supervisor / 运行诊断 / 运行开发 / 运行验收 / 运行归档
  - 复制续跑提示词 / 打开最新报告 / 停止当前 Worker
- 人脸系统卡片：3 个按钮
  - 启动 Runtime / 查看报告 / 查看详情
- 状态 badge：待命/正在调度/正在诊断/正在写代码/正在验收/正在归档/M2 阻塞/允许进入 M3/疑似卡住/已停止

### Workers（工作节点）
- 每个 worker 一张卡，显示状态/运行按钮/报告按钮/展开日志

### Logs（实时日志）
- 日志文件选择下拉
- 自动滚动开关

### Reports（报告）
- 关键报告快捷入口（9 个）
- 按时间/名称排序
- 复制内容按钮

### Timeline（执行历史）
- 按项目/worker/动作筛选
- 时间线可视化

### Alerts（告警）
- 按级别筛选（全部/信息/警告/错误）
- 确认按钮

### Settings（设置）
- 项目配置展示
- 安全策略展示
- 进程列表

## 4. 状态判定逻辑

### runtime_state 判定
1. tmux session 不存在 → `STOPPED`
2. ps 有 hermes + supervisor → `RUNNING_SUPERVISOR`（is_developing=true, is_writing_code=false）
3. ps 有 hermes + builder → `RUNNING_BUILDER`（is_developing=true, is_writing_code=true）
4. ps 有 hermes + verifier → `RUNNING_VERIFIER`（is_developing=true, is_writing_code=false）
5. ps 有 hermes + diagnostician → `RUNNING_DIAGNOSTICIAN`（is_developing=true, is_writing_code=false）
6. ps 有 hermes + archivist → `RUNNING_ARCHIVIST`（is_developing=true, is_writing_code=false）
7. tmux 在但无 active worker → `READY_IDLE`
8. 进程在但日志 10 分钟未更新 → `ERROR_STUCK`

### M2/M3 Gate 判定
综合读取 7 个文件：
- CHECKPOINT.md, HANDOFF.md, RESUME_PROMPT.md
- verifier-report.md, final-report.md, diagnosis-report.md
- M2_CONTINUATION_FIX_REPORT.md, before-after-comparison-v2.md

任一文件出现以下情况 → M2 未通过：
- M2 FAIL / M2 Pass != YES
- source_text_span = 0/N
- material_group = 0/N
- Q7 未恢复
- fallback_failed > 0

M2 未通过时强制：
- current_stage = M2_CLOSE_GATE
- gate_status = BLOCKED
- m3_allowed = false

只有所有指标通过时才允许 M3。

### explanation_zh 自动生成
后端根据 runtime_state + m2_pass + block_reasons 自动生成一句话中文解释。

## 5. M2/M3 Gate 修复说明

修复前：行测系统显示 Current: M3, M2 Pass: NO — 明显矛盾。
修复后：
- 强制规则：M2 未通过时 current_stage 必须为 M2_CLOSE_GATE，不允许显示 M3
- m3_allowed=false 时 gate_status=BLOCKED
- 阻塞原因从多个报告文件综合提取，不再只看 CHECKPOINT
- 当前实际状态：M2_CLOSE_GATE, m2_pass=False, m3_allowed=False, BLOCKED

## 6. 人脸系统接入说明

- 监控 tmux session `comfyui-amd-agents` 是否存在
- 解析 STATUS.md 读取 Phase/任务类型
- 解析 hardware-report.md 读取 GPU 信息
- 不读取 .env，不展示原始人脸照片
- 不自动安装 ROCm/驱动/大模型
- GPU API 返回结构化数据，即使 rocm-smi 不存在也有 fallback（sysfs）
- 人脸系统 orchestrator 已验证：`cmd_run_worker` 使用 `tmux send-keys`，非 echo

## 7. 安全白名单说明

允许命令：
- bash scripts/agent-orchestrator.sh {start|status|run-worker|resume}
- tmux list-windows / capture-pane（只读）
- ps / stat / ls / tail（只读）

禁止：
- git push, rm -rf, DROP DATABASE, cat .env
- 任意 shell, curl, wget
- 读取 .env, *.key, *.pem

prompt_file 限制：
- 禁止路径穿越 `..`
- 只允许 `.agent/`, `.agent/workers/`, `.agent/runs/` 路径下
- 禁止指向 .env / .key / .pem / secret / password

## 8. 脱敏策略

自动遮盖（正则）：
- sk-[a-zA-Z0-9]+
- Bearer token
- API_KEY / api_key
- PRIVATE_KEY
- password
- token="..."

禁止读取：.env, *.env, *.key, *.pem

所有 API 返回和 WebSocket 推送都经过 Redactor 处理。

## 9. 测试结果

```
Unit tests: 19 passed, 0 failed
API tests: 15 tests (需 server 运行)
Frontend build: 通过 (277KB)
```

覆盖：
- config 加载
- 脱敏（sk-*/Bearer/API_KEY/token/PRIVATE_KEY/password）
- 白名单命令允许/拒绝
- 路径穿越拒绝
- .env 封锁
- DB 读写
- tmux 探测
- 报告扫描
- 关键文件检查
- exam card 解析
- RuntimeDecision 字段完整性
- M2 gate 逻辑（current_stage != M3 when m2_pass=false）
- M2 block reasons 非空
- explanation_zh 全项目非空
- GPU 结构化信息
- file-changes 不含 .env
- prompt_file 路径验证

## 10. 启动命令

```bash
cd /home/carry/agent-dashboard
./start.sh
# 打开 http://127.0.0.1:8765
```

## 11. 当前已知限制

1. GPU 信息依赖 rocm-smi 或 sysfs，无 NVIDIA GPU 支持
2. 文件变更只扫描 report/log/keyfile/debug 目录，不监控实时文件系统
3. WebSocket 只做状态推送，不做命令下发
4. M2 gate 判定依赖文本匹配，如果报告格式变化可能需要调整
5. 前端无路由鉴权，token 只在 API 层验证
6. 人脸系统 GPU 信息需要 rocm-smi 或 sysfs，sudo 缺失时降级显示

## 12. 后续 v1.2/v2 计划

- v1.2: 实时文件系统监控 (inotify/watchdog)
- v1.2: 前端路由守卫 + 登录页
- v1.2: GPU 显存实时图表 (echarts)
- v1.2: xterm.js 终端面板
- v2: 多用户权限管理
- v2: 告警规则可配置化
- v2: 报告 diff 对比
- v2: 自动定时巡检
