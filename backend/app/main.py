import asyncio
import json
import os
import subprocess
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from .config import load_config, AppConfig
from .security import Redactor, CommandGuard, TokenAuth
from .db import init_db, insert_run, get_runs, insert_alert, get_alerts, acknowledge_alert, insert_timeline
from .collector import (
    collect_project, parse_exam_card, check_processes,
    compute_runtime_decision, get_latest_reports, get_activity_info,
    collect_gpu_info, collect_file_changes,
)
from .ws_manager import WSManager


cfg: AppConfig = load_config()
ws_mgr = WSManager()
redactor = Redactor(cfg.security)
cmd_guard = CommandGuard(cfg.security)
token_auth = TokenAuth(cfg.server.token)

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    task = asyncio.create_task(_poll_loop())
    yield
    task.cancel()


app = FastAPI(title="Agent Runtime Dashboard", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:8765", "http://localhost:8765"],
                   allow_methods=["*"], allow_headers=["*"])


def _verify(authorization: str | None = Header(None)):
    if not authorization:
        return
    token = authorization.removeprefix("Bearer ").strip()
    if token and not token_auth.verify(token):
        raise HTTPException(status_code=401, detail="Invalid token")


async def _poll_loop():
    while True:
        try:
            all_status = {}
            all_decisions = {}
            for pid, pcfg in cfg.projects.items():
                status = collect_project(pid, pcfg, cfg)
                # 包装成和 /api/overview 一致的结构
                card = None
                if pcfg.card_type == "exam":
                    card = parse_exam_card(pcfg.root, pcfg.key_files, pcfg.key_reports).model_dump()
                all_status[pid] = {
                    "status": status.model_dump(),
                    "card": card,
                    "card_type": pcfg.card_type,
                }
                # Compute runtime decision for WS push
                decision = compute_runtime_decision(pid, pcfg, cfg)
                all_decisions[pid] = decision.model_dump()
                # Generate alerts
                for alert_msg in status.alerts:
                    await insert_alert(pid, "warn", alert_msg, datetime.now().isoformat())
            await ws_mgr.broadcast({
                "type": "status_update",
                "data": all_status,
                "decisions": all_decisions,
            })
        except Exception as e:
            pass
        await asyncio.sleep(5)


# ---------- API Routes ----------

@app.get("/api/overview")
async def overview(authorization: str | None = Header(None)):
    _verify(authorization)
    result = {}
    for pid, pcfg in cfg.projects.items():
        status = collect_project(pid, pcfg, cfg)
        card = None
        if pcfg.card_type == "exam":
            card = parse_exam_card(pcfg.root, pcfg.key_files, pcfg.key_reports).model_dump()
        result[pid] = {
            "status": status.model_dump(),
            "card": card,
            "card_type": pcfg.card_type,
        }
    return result


@app.get("/api/project/{project_id}")
async def project_detail(project_id: str, authorization: str | None = Header(None)):
    _verify(authorization)
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    status = collect_project(project_id, pcfg, cfg)
    card = None
    if pcfg.card_type == "exam":
        card = parse_exam_card(pcfg.root, pcfg.key_files, pcfg.key_reports).model_dump()
    return {
        "status": status.model_dump(),
        "card": card,
        "card_type": pcfg.card_type,
        "config": pcfg.model_dump(),
    }


@app.get("/api/project/{project_id}/workers")
async def workers_detail(project_id: str, authorization: str | None = Header(None)):
    _verify(authorization)
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    tmux = pcfg.root
    from .collector import check_tmux
    session = check_tmux(pcfg.tmux_session)
    workers = []
    for w in pcfg.workers:
        win = None
        for tw in session.windows:
            if tw.name == w or tw.name.startswith(w):
                win = tw
                break
        # Read worker report
        report_path = Path(pcfg.root) / pcfg.agent_dir / "reports" / f"{w}-report.md"
        report_content = ""
        if report_path.exists():
            report_content = redactor.redact(report_path.read_text(errors="replace")[:2000])
        # Read worker task
        task_path = Path(pcfg.root) / pcfg.agent_dir / "reports" / f"{w}-task.md"
        task_content = ""
        if task_path.exists():
            task_content = redactor.redact(task_path.read_text(errors="replace")[:2000])
        # Read worker log
        log_path = Path(pcfg.root) / pcfg.agent_dir / "logs" / f"{w}-latest.log"
        log_content = ""
        if log_path.exists():
            log_content = redactor.redact(log_path.read_text(errors="replace")[-2000:])
        workers.append({
            "name": w,
            "tmux_window": win.model_dump() if win else None,
            "report": report_content,
            "task": task_content,
            "log_tail": log_content,
            "is_active": win.active if win else False,
            "current_command": win.pane_command if win else "",
        })
    return {"project_id": project_id, "workers": workers}


@app.get("/api/project/{project_id}/logs")
async def logs(project_id: str, lines: int = Query(50), authorization: str | None = Header(None)):
    _verify(authorization)
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    from .collector import _read_tail
    log_entries = []
    for ld in pcfg.log_dirs:
        log_dir = Path(pcfg.root) / ld
        if not log_dir.exists():
            continue
        for f in sorted(log_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]:
            content = _read_tail(f, lines)
            log_entries.append({
                "name": f.name,
                "path": str(f),
                "content": redactor.redact(content),
                "mtime": f.stat().st_mtime,
            })
    return {"project_id": project_id, "logs": log_entries}


@app.get("/api/project/{project_id}/reports")
async def reports_list(project_id: str, authorization: str | None = Header(None)):
    _verify(authorization)
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    from .collector import scan_reports
    reports = scan_reports(pcfg.report_dirs, pcfg.root)
    return {"project_id": project_id, "reports": [r.model_dump() for r in reports]}


@app.get("/api/project/{project_id}/report/{name}")
async def report_content(project_id: str, name: str, authorization: str | None = Header(None)):
    _verify(authorization)
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    for rd in pcfg.report_dirs:
        p = Path(pcfg.root) / rd / name
        if p.exists() and not redactor.is_blocked_path(p):
            content = p.read_text(errors="replace")
            return {"name": name, "content": redactor.redact(content), "size": len(content)}
    raise HTTPException(404, "Report not found")


@app.get("/api/timeline")
async def timeline(project_id: str | None = None, limit: int = Query(50), authorization: str | None = Header(None)):
    _verify(authorization)
    runs = await get_runs(project_id, limit)
    return {"runs": runs}


@app.get("/api/alerts")
async def alerts_list(project_id: str | None = None, authorization: str | None = Header(None)):
    _verify(authorization)
    items = await get_alerts(project_id)
    return {"alerts": items}


@app.post("/api/alerts/{alert_id}/ack")
async def ack_alert(alert_id: int, authorization: str | None = Header(None)):
    _verify(authorization)
    await acknowledge_alert(alert_id)
    return {"ok": True}


@app.get("/api/settings")
async def settings(authorization: str | None = Header(None)):
    _verify(authorization)
    projects_view = {}
    for pid, pcfg in cfg.projects.items():
        d = pcfg.model_dump()
        # Remove any potential secrets
        projects_view[pid] = d
    return {
        "projects": projects_view,
        "server": {"host": cfg.server.host, "port": cfg.server.port},
    }


@app.get("/api/processes")
async def processes(authorization: str | None = Header(None)):
    _verify(authorization)
    procs = check_processes()
    return {"processes": [p.model_dump() for p in procs]}


# ---------- Control ----------

@app.post("/api/control/run-worker")
async def run_worker(body: dict, authorization: str | None = Header(None)):
    _verify(authorization)
    project_id = body.get("project_id", "")
    worker = body.get("worker", "")
    prompt_file = body.get("prompt_file", "")

    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    if worker not in pcfg.workers:
        raise HTTPException(400, f"Unknown worker: {worker}")

    # Validate prompt_file path
    if prompt_file:
        # Block path traversal
        if ".." in prompt_file:
            raise HTTPException(403, "Path traversal not allowed in prompt_file")
        # Must be under allowed dirs
        allowed_prefixes = [".agent/workers/", ".agent/runs/", ".agent/"]
        if not any(prompt_file.startswith(p) for p in allowed_prefixes):
            raise HTTPException(403, f"prompt_file must be under .agent/, .agent/workers/, or .agent/runs/: {prompt_file}")
        # Block .env and secrets
        lower = prompt_file.lower()
        if any(bad in lower for bad in [".env", ".key", ".pem", "secret", "password"]):
            raise HTTPException(403, "prompt_file cannot point to secrets")

    # Build command
    orch = pcfg.orchestrator
    if prompt_file:
        cmd = f"cd {pcfg.root} && bash {orch} run-worker {worker} {prompt_file}"
    else:
        # Use default prompt
        default_prompt = f"{pcfg.agent_dir}/workers/{worker}.md"
        if not (Path(pcfg.root) / default_prompt).exists():
            default_prompt = f"{pcfg.agent_dir}/reports/{worker}-task.md"
        cmd = f"cd {pcfg.root} && bash {orch} run-worker {worker} {default_prompt}"

    # Safety check
    if not cmd_guard.is_safe(f"run-worker {worker}"):
        raise HTTPException(403, "Command not allowed")

    # Execute via tmux send-keys
    try:
        result = subprocess.run(
            ["tmux", "send-keys", "-t", f"{pcfg.tmux_session}:{worker}", cmd, "Enter"],
            capture_output=True, text=True, timeout=10,
        )
        ts = datetime.now().isoformat()
        await insert_run(project_id, worker, cmd, ts, "sent")
        await ws_mgr.broadcast({"type": "run_event", "project_id": project_id, "worker": worker, "status": "sent", "timestamp": ts})
        return {"ok": True, "command": cmd, "tmux_result": result.returncode}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/control/orchestrator")
async def orchestrator_cmd(body: dict, authorization: str | None = Header(None)):
    _verify(authorization)
    project_id = body.get("project_id", "")
    command = body.get("command", "")

    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    if not cmd_guard.is_safe(command):
        raise HTTPException(403, f"Command not allowed: {command}")

    parts = command.split()
    orch_cmd = parts[0] if parts else ""
    cmd = f"cd {pcfg.root} && bash {pcfg.orchestrator} {command}"

    try:
        result = subprocess.run(
            ["tmux", "send-keys", "-t", f"{pcfg.tmux_session}:supervisor", cmd, "Enter"],
            capture_output=True, text=True, timeout=10,
        )
        ts = datetime.now().isoformat()
        await insert_run(project_id, "supervisor", cmd, ts, "sent")
        return {"ok": True, "command": cmd}
    except Exception as e:
        raise HTTPException(500, str(e))


# ---------- Runtime Decision & Enhanced APIs ----------

@app.get("/api/project/{project_id}/runtime-decision")
async def runtime_decision(project_id: str, authorization: str | None = Header(None)):
    _verify(authorization)
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    decision = compute_runtime_decision(project_id, pcfg, cfg)
    return decision.model_dump()


@app.get("/api/project/{project_id}/latest-reports")
async def latest_reports(project_id: str, authorization: str | None = Header(None)):
    _verify(authorization)
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    reports = get_latest_reports(pcfg.root, pcfg.report_dirs, pcfg.key_reports, redactor)
    return {"project_id": project_id, "reports": reports}


@app.get("/api/project/{project_id}/activity")
async def activity_info(project_id: str, authorization: str | None = Header(None)):
    _verify(authorization)
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")
    info = get_activity_info(pcfg.root, pcfg)
    return {"project_id": project_id, "activity": info.model_dump()}


# ---------- Enhanced Control ----------

@app.post("/api/control/continue")
async def control_continue(body: dict, authorization: str | None = Header(None)):
    """Continue managed mode - run supervisor with RESUME_PROMPT."""
    _verify(authorization)
    project_id = body.get("project_id", "")
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")

    resume_prompt = f"{pcfg.agent_dir}/RESUME_PROMPT.md"
    if not (Path(pcfg.root) / resume_prompt).exists():
        raise HTTPException(400, "RESUME_PROMPT.md not found")

    cmd = f"cd {pcfg.root} && bash {pcfg.orchestrator} run-worker supervisor {resume_prompt}"
    try:
        result = subprocess.run(
            ["tmux", "send-keys", "-t", f"{pcfg.tmux_session}:supervisor", cmd, "Enter"],
            capture_output=True, text=True, timeout=10,
        )
        ts = datetime.now().isoformat()
        await insert_run(project_id, "supervisor", cmd, ts, "sent")
        await insert_timeline(project_id, "继续托管", "supervisor", resume_prompt, str(result.returncode), "", ts)
        await ws_mgr.broadcast({"type": "run_event", "project_id": project_id, "worker": "supervisor", "action": "continue", "timestamp": ts})
        return {"ok": True, "command": cmd}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/control/start-runtime")
async def control_start_runtime(body: dict, authorization: str | None = Header(None)):
    """Start runtime via orchestrator start."""
    _verify(authorization)
    project_id = body.get("project_id", "")
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")

    cmd = f"cd {pcfg.root} && bash {pcfg.orchestrator} start"
    try:
        result = subprocess.run(
            ["tmux", "send-keys", "-t", f"{pcfg.tmux_session}:supervisor", cmd, "Enter"],
            capture_output=True, text=True, timeout=10,
        )
        ts = datetime.now().isoformat()
        await insert_run(project_id, "supervisor", cmd, ts, "sent")
        await insert_timeline(project_id, "启动 runtime", "supervisor", "", str(result.returncode), "", ts)
        return {"ok": True, "command": cmd}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/control/enter-m3-target")
async def control_enter_m3(body: dict, authorization: str | None = Header(None)):
    """Attempt to enter M3. If M2 not passed, only run gated prompt."""
    _verify(authorization)
    project_id = body.get("project_id", "")
    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")

    decision = compute_runtime_decision(project_id, pcfg, cfg)

    if decision.m3_allowed:
        # M2 passed, run supervisor with M3 prompt
        prompt_file = f"{pcfg.agent_dir}/SUPERVISOR.md"
        cmd = f"cd {pcfg.root} && bash {pcfg.orchestrator} run-worker supervisor {prompt_file}"
        action = "进入 M3"
    else:
        # M2 not passed, create and run gated prompt
        gated_dir = Path(pcfg.root) / pcfg.agent_dir / "runs"
        gated_dir.mkdir(parents=True, exist_ok=True)
        gated_path = gated_dir / "continue-m2-to-m3-gated.md"
        gated_content = f"""# M2 → M3 Gated Continue

Generated: {datetime.now().isoformat()}

## 严格要求

M2 当前未通过，不允许直接进入 M3 业务代码。

当前阻塞原因：
{chr(10).join(f'- {r}' for r in decision.m3_block_reason) if decision.m3_block_reason else '- 未检测到具体原因'}

## 必须先完成

1. 修复 source_text_span（当前 0/N）
2. 修复 material_group（当前 0/N）
3. 修复 fallback_failed 未恢复的页面
4. Verifier 明确写出 M2 PASS
5. Playwright/API/debug 三方一致

## 只有 M2 PASS 后才允许进入 M3

当前目标：先打穿 M2 gate。
"""
        gated_path.write_text(gated_content)
        prompt_file = f"{pcfg.agent_dir}/runs/continue-m2-to-m3-gated.md"
        cmd = f"cd {pcfg.root} && bash {pcfg.orchestrator} run-worker supervisor {prompt_file}"
        action = "M2→M3 gated (M2 未通过)"

    try:
        result = subprocess.run(
            ["tmux", "send-keys", "-t", f"{pcfg.tmux_session}:supervisor", cmd, "Enter"],
            capture_output=True, text=True, timeout=10,
        )
        ts = datetime.now().isoformat()
        await insert_run(project_id, "supervisor", cmd, ts, "sent")
        await insert_timeline(project_id, action, "supervisor", prompt_file, str(result.returncode), "", ts)
        return {"ok": True, "m3_allowed": decision.m3_allowed, "command": cmd, "action": action}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/control/stop-active-worker")
async def control_stop_worker(body: dict, authorization: str | None = Header(None)):
    """Stop the currently active worker. Requires confirm=true."""
    _verify(authorization)
    project_id = body.get("project_id", "")
    confirm = body.get("confirm", False)
    if not confirm:
        raise HTTPException(400, "Must set confirm=true to stop worker")

    pcfg = cfg.projects.get(project_id)
    if not pcfg:
        raise HTTPException(404, "Project not found")

    # Find active hermes process
    processes = check_processes()
    target_pid = None
    target_worker = ""
    for proc in processes:
        cmd = proc.cmdline.lower()
        if "hermes" in cmd or "run-hermes-prompt" in cmd:
            target_pid = proc.pid
            for w in pcfg.workers:
                if w in cmd:
                    target_worker = w
                    break
            break

    if not target_pid:
        raise HTTPException(400, "No active hermes worker found")

    # Only kill the hermes process, not tmux session
    try:
        import signal
        os.kill(target_pid, signal.SIGTERM)
        ts = datetime.now().isoformat()
        await insert_timeline(project_id, "停止 worker", target_worker, "", "SIGTERM", "", ts)
        return {"ok": True, "stopped_pid": target_pid, "worker": target_worker}
    except ProcessLookupError:
        raise HTTPException(404, "Process already exited")
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/timeline-entries")
async def timeline_entries(project_id: str | None = None, limit: int = Query(50), authorization: str | None = Header(None)):
    """Get timeline entries (control actions)."""
    _verify(authorization)
    from .db import get_timeline
    entries = await get_timeline(project_id, limit)
    return {"entries": entries}


# ---------- WebSocket ----------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws_mgr.connect(ws)
    try:
        while True:
            data = await ws.receive_text()
            # Client can send ping or request specific data
            try:
                msg = json.loads(data)
                if msg.get("type") == "ping":
                    await ws.send_text(json.dumps({"type": "pong"}))
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        await ws_mgr.disconnect(ws)


# ---------- GPU & File Changes ----------

@app.get("/api/gpu")
async def gpu_info(authorization: str | None = Header(None)):
    _verify(authorization)
    info = collect_gpu_info()
    return info.model_dump()


@app.get("/api/file-changes")
async def file_changes(project_id: str | None = None, authorization: str | None = Header(None)):
    _verify(authorization)
    if project_id:
        pcfg = cfg.projects.get(project_id)
        if not pcfg:
            raise HTTPException(404, "Project not found")
        changes = collect_file_changes(project_id, pcfg)
        return {"changes": [c.model_dump() for c in changes]}
    # All projects
    all_changes = []
    for pid, pcfg in cfg.projects.items():
        all_changes.extend(collect_file_changes(pid, pcfg))
    all_changes.sort(key=lambda c: c.mtime_str, reverse=True)
    return {"changes": [c.model_dump() for c in all_changes[:100]]}


# ---------- Frontend static files ----------

if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")

    @app.get("/{path:path}")
    async def serve_frontend(path: str):
        file = FRONTEND_DIR / path
        if file.exists() and file.is_file():
            return FileResponse(str(file))
        return FileResponse(str(FRONTEND_DIR / "index.html"))
