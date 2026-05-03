# Preflight: Agent Dashboard v1 状态检查

**日期**: 2026-05-03

## 当前状态

- **前端 build**: 通过 (50 modules, 267KB)
- **Smoke test**: 15 passed, 0 failed
- **Server**: 未运行（需要手动 ./start.sh）

## 已有 API（全部已实现）

| API | 状态 |
|-----|------|
| GET /api/overview | 已有 |
| GET /api/project/{id} | 已有 |
| GET /api/project/{id}/workers | 已有 |
| GET /api/project/{id}/logs | 已有 |
| GET /api/project/{id}/reports | 已有 |
| GET /api/project/{id}/report/{name} | 已有 |
| GET /api/project/{id}/runtime-decision | 已有 |
| GET /api/project/{id}/latest-reports | 已有 |
| GET /api/project/{id}/activity | 已有 |
| GET /api/timeline | 已有 |
| GET /api/timeline-entries | 已有 |
| GET /api/alerts | 已有 |
| GET /api/settings | 已有 |
| GET /api/processes | 已有 |
| GET /api/gpu | 已有 |
| GET /api/file-changes | 已有 |
| POST /api/control/run-worker | 已有 |
| POST /api/control/orchestrator | 已有 |
| POST /api/control/continue | 已有 |
| POST /api/control/start-runtime | 已有 |
| POST /api/control/enter-m3-target | 已有 |
| POST /api/control/stop-active-worker | 已有 |
| POST /api/alerts/{id}/ack | 已有 |
| WebSocket /ws | 已有 |

## 已有页面（全部已中文化）

| 页面 | 状态 |
|------|------|
| Overview (总览) | 已有，已中文 |
| Workers (工作节点) | 已有，已中文 |
| Logs (实时日志) | 已有，已中文 |
| Reports (报告) | 已有，已中文 |
| Timeline (执行历史) | 已有，已中文 |
| Alerts (告警) | 已有，已中文 |
| Settings (设置) | 已有，已中文 |
| ProjectDetail | 已有，已中文 |

## 缺失功能

1. **Overview**: 缺少独立 worker 运行按钮（Supervisor/Diagnostician/Builder/Verifier/Archivist）
2. **Overview**: 人脸系统卡片信息不够详细
3. **Logs**: 缺少日志文件选择下拉
4. **Reports**: 缺少关键报告快捷入口、复制功能、按时间排序
5. **Backend**: run-worker 缺少 prompt_file 路径穿越校验
6. **Tests**: 缺少部分测试用例

## 预计修改文件

1. `frontend/src/pages/Overview.tsx` — 增加 worker 按钮、人脸卡片增强
2. `frontend/src/pages/Logs.tsx` — 增加日志文件选择
3. `frontend/src/pages/Reports.tsx` — 增加关键报告快捷、复制、排序
4. `backend/app/main.py` — 增加 prompt_file 路径校验
5. `tests/test_smoke.py` — 补充测试用例
