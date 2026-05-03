import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

from .config import AppConfig, ProjectConfig
from .models import (
    ActivityInfo, ExamCard, FileChange, GPUInfo, KeyFileStatus, ProcessInfo,
    ProjectStatus, ReportFile, RuntimeDecision, TmuxSession, TmuxWindow, Alert,
)
from .security import Redactor


def _mtime_str(p: Path) -> str:
    try:
        return datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ""


def _read_tail(path: Path, lines: int = 30) -> str:
    try:
        if not path.exists():
            return ""
        text = path.read_text(errors="replace")
        return "\n".join(text.splitlines()[-lines:])
    except Exception:
        return ""


def check_tmux(session_name: str) -> TmuxSession:
    try:
        import libtmux
        server = libtmux.Server()
        sess = server.sessions.get(session_name=session_name)
        if sess is None:
            return TmuxSession(name=session_name, exists=False)
        windows = []
        active_win = ""
        for w in sess.windows:
            is_active = w.window_active == "1"
            if is_active:
                active_win = w.name
            pane_cmd = ""
            pane_path = ""
            try:
                panes = w.panes
                if panes:
                    pane_cmd = panes[0].pane_current_command or ""
                    pane_path = panes[0].pane_current_path or ""
            except Exception:
                pass
            windows.append(TmuxWindow(
                name=w.name,
                index=int(w.window_index),
                active=is_active,
                pane_command=pane_cmd,
                pane_current_path=pane_path,
            ))
        return TmuxSession(name=session_name, exists=True, windows=windows, active_window=active_win)
    except Exception:
        pass
    # fallback: subprocess
    try:
        result = subprocess.run(
            ["tmux", "list-windows", "-t", session_name, "-F", "#{window_index}\t#{window_name}\t#{window_active}\t#{pane_current_command}"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode != 0:
            return TmuxSession(name=session_name, exists=False)
        windows = []
        active_win = ""
        for line in result.stdout.strip().splitlines():
            parts = line.split("\t")
            if len(parts) >= 4:
                idx, name, active, cmd = parts[0], parts[1], parts[2], parts[3]
                is_active = active == "1"
                if is_active:
                    active_win = name
                windows.append(TmuxWindow(name=name, index=int(idx), active=is_active, pane_command=cmd))
        return TmuxSession(name=session_name, exists=True, windows=windows, active_window=active_win)
    except Exception:
        return TmuxSession(name=session_name, exists=False)


def check_processes(keywords: list[str] | None = None) -> list[ProcessInfo]:
    if keywords is None:
        keywords = ["hermes", "codex", "python", "tmux", "node", "uvicorn"]
    import psutil
    results = []
    seen_pids = set()
    for proc in psutil.process_iter(["pid", "name", "cmdline", "cpu_percent", "memory_info"]):
        try:
            info = proc.info
            cmdline = " ".join(info.get("cmdline") or [])
            name = info.get("name", "")
            matched = any(kw in name.lower() or kw in cmdline.lower() for kw in keywords)
            if not matched:
                continue
            pid = info["pid"]
            if pid in seen_pids:
                continue
            seen_pids.add(pid)
            mem = 0.0
            mi = info.get("memory_info")
            if mi:
                mem = mi.rss / 1024 / 1024
            results.append(ProcessInfo(
                pid=pid,
                name=name,
                cmdline=cmdline[:200],
                cpu_percent=info.get("cpu_percent", 0.0),
                memory_mb=round(mem, 1),
            ))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return results[:30]


def scan_reports(report_dirs: list[str], root: str) -> list[ReportFile]:
    reports = []
    for rd in report_dirs:
        d = Path(root) / rd
        if not d.exists():
            continue
        for f in sorted(d.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
            reports.append(ReportFile(
                path=str(f),
                name=f.name,
                size=f.stat().st_size,
                mtime=f.stat().st_mtime,
                mtime_str=_mtime_str(f),
            ))
        for f in sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            reports.append(ReportFile(
                path=str(f),
                name=f.name,
                size=f.stat().st_size,
                mtime=f.stat().st_mtime,
                mtime_str=_mtime_str(f),
            ))
    return reports[:30]


def check_key_files(key_files: dict[str, str], root: str) -> list[KeyFileStatus]:
    results = []
    for name, rel in key_files.items():
        p = Path(root) / rel
        results.append(KeyFileStatus(
            name=name,
            path=str(p),
            exists=p.exists(),
            mtime=p.stat().st_mtime if p.exists() else None,
            mtime_str=_mtime_str(p) if p.exists() else "",
        ))
    return results


def parse_exam_card(root: str, key_files: dict[str, str], key_reports: list[str]) -> ExamCard:
    card = ExamCard()
    # Parse CHECKPOINT for M stage
    cp = Path(root) / key_files.get("checkpoint", ".agent/CHECKPOINT.md")
    if cp.exists():
        text = cp.read_text(errors="replace")
        for line in text.splitlines():
            ll = line.lower()
            if "m2" in ll and ("fail" in ll or "pass" in ll):
                card.m2_pass = "pass" in ll
            if "m3" in ll:
                card.current_m_stage = "M3"
            elif "m2" in ll and not card.current_m_stage:
                card.current_m_stage = "M2"
        if not card.current_m_stage:
            card.current_m_stage = "M2"
    # Parse STATUS.json
    sj = Path(root) / key_files.get("status", ".agent/STATUS.json")
    if sj.exists():
        try:
            data = json.loads(sj.read_text())
            phase = data.get("phase", "")
            if "M" in str(phase):
                card.current_m_stage = str(phase)
        except Exception:
            pass
    # Parse verifier report for gate info
    vr = Path(root) / ".agent/reports/verifier-report.md"
    if vr.exists():
        text = vr.read_text(errors="replace")
        for line in text.splitlines():
            ll = line.lower()
            if "m2" in ll and "pass" in ll:
                card.m2_pass = True
            if "m2" in ll and "fail" in ll:
                card.m2_pass = False
            if "source_text_span" in ll:
                if "0/" in line:
                    card.source_text_span_coverage = "0/N"
                else:
                    for part in line.split():
                        if "/" in part and part[0].isdigit():
                            card.source_text_span_coverage = part
            if "material_group" in ll:
                if "0/" in line:
                    card.material_group_coverage = "0/N"
                else:
                    for part in line.split():
                        if "/" in part and part[0].isdigit():
                            card.material_group_coverage = part
    # Parse diagnosis report for Q7 and fallback
    dr = Path(root) / ".agent/reports/diagnosis-report.md"
    if dr.exists():
        text = dr.read_text(errors="replace")
        for line in text.splitlines():
            ll = line.lower()
            if "q7" in ll or "question 7" in ll:
                if "recover" in ll:
                    card.q7_recovered = True
                elif "fail" in ll or "miss" in ll:
                    card.q7_recovered = False
            if "fallback_failed" in ll:
                import re
                nums = re.findall(r"(\d+)", line)
                if nums:
                    card.fallback_failed_count = int(nums[-1])
    # Latest reports
    for rp in key_reports:
        p = Path(root) / rp
        if p.exists():
            card.latest_reports[p.name] = _mtime_str(p)
    return card


def _read_file_text(path: Path, max_bytes: int = 50000) -> str:
    try:
        if not path.exists():
            return ""
        return path.read_text(errors="replace")[:max_bytes]
    except Exception:
        return ""


def _detect_active_worker(processes: list[ProcessInfo]) -> tuple[str, bool]:
    """Detect active worker from process list. Returns (worker_name, is_writing_code)."""
    for proc in processes:
        cmd = proc.cmdline.lower()
        if "hermes" not in cmd and "run-hermes-prompt" not in cmd:
            continue
        for w in ["supervisor", "builder", "verifier", "diagnostician", "archivist"]:
            if w in cmd:
                return w, w == "builder"
    return "", False


def _parse_m2_status(root: str) -> tuple[bool, list[str]]:
    """Parse M2 pass status from multiple report files. Returns (m2_pass, block_reasons)."""
    block_reasons = []
    m2_pass = False
    m2_explicit_fail = False

    # 1. Check verifier report
    vr = Path(root) / ".agent/reports/verifier-report.md"
    if vr.exists():
        text = _read_file_text(vr)
        text_lower = text.lower()
        if "m2: pass" in text_lower or "m2 pass" in text_lower:
            m2_pass = True
        if "m2: fail" in text_lower or "m2 fail" in text_lower:
            m2_pass = False
            m2_explicit_fail = True
            block_reasons.append("verifier 判定 M2 FAIL")
        for line in text.splitlines():
            ll = line.lower()
            if "source_text_span" in ll and "0/" in line:
                block_reasons.append("source_text_span=0/N")
            if "material_group" in ll and "0/" in line:
                block_reasons.append("material_group=0/N")

    # 2. Check final report
    fr = Path(root) / ".agent/reports/final-report.md"
    if fr.exists():
        text = _read_file_text(fr)
        text_lower = text.lower()
        if "m2 fail" in text_lower:
            m2_pass = False
            m2_explicit_fail = True
        if "m3 blocked by m2" in text_lower:
            block_reasons.append("final-report: M3 blocked by M2")

    # 3. Check CHECKPOINT.md
    cp = Path(root) / ".agent/CHECKPOINT.md"
    if cp.exists():
        text = _read_file_text(cp)
        text_lower = text.lower()
        if any(kw in text_lower for kw in ["m2 仍 fail", "m2: fail", "m2 仍未通过", "m2 fail"]):
            m2_pass = False
            m2_explicit_fail = True

    # 4. Check HANDOFF.md
    ho = Path(root) / ".agent/HANDOFF.md"
    if ho.exists():
        text = _read_file_text(ho)
        text_lower = text.lower()
        if "m2" in text_lower and "fail" in text_lower:
            m2_explicit_fail = True
        if "m2" in text_lower and "pass" in text_lower and "fail" not in text_lower:
            m2_pass = True

    # 5. Check RESUME_PROMPT.md
    rp = Path(root) / ".agent/RESUME_PROMPT.md"
    if rp.exists():
        text = _read_file_text(rp)
        text_lower = text.lower()
        if "m2" in text_lower and "fail" in text_lower:
            m2_explicit_fail = True

    # 6. Check M2_CONTINUATION_FIX_REPORT
    m2fix = Path(root) / "debug/hermes/20260502-222819-M2-longrun/M2_CONTINUATION_FIX_REPORT.md"
    if m2fix.exists():
        text = _read_file_text(m2fix)
        text_lower = text.lower()
        if "m2" in text_lower and "pass" in text_lower and "fail" not in text_lower:
            m2_pass = True
        if "m2" in text_lower and "fail" in text_lower:
            m2_explicit_fail = True

    # 7. Check comparison report for specific failures
    comp = Path(root) / "debug/hermes/20260502-222819-M2-longrun/M2_CONTROLLED_RERUN_V2/before-after-comparison-v2.md"
    if comp.exists():
        text = _read_file_text(comp)
        text_lower = text.lower()
        if "source_text_span: 0/8" in text_lower or "source_text_span remains 0/8" in text_lower:
            if "source_text_span=0/N" not in block_reasons:
                block_reasons.append("source_text_span=0/8")
        if "material_group: 0/8" in text_lower or "material_group remains 0/8" in text_lower:
            if "material_group=0/N" not in block_reasons:
                block_reasons.append("material_group=0/8")

    # 8. Check diagnosis report for Q7 and fallback
    dr = Path(root) / ".agent/reports/diagnosis-report.md"
    if dr.exists():
        text = _read_file_text(dr)
        text_lower = text.lower()
        if "fallback_failed" in text_lower:
            import re
            nums = re.findall(r"fallback_failed[:\s]+(\d+)", text_lower)
            if nums and int(nums[0]) > 0:
                block_reasons.append(f"fallback_failed={nums[0]}")
        # Q7 check
        q7_recovered = False
        q7_not_recovered = False
        for line in text.splitlines():
            ll = line.lower()
            if ("q7" in ll or "question 7" in ll) and "recover" in ll:
                q7_recovered = True
            if ("q7" in ll or "question 7" in ll) and ("fail" in ll or "miss" in ll or "not" in ll):
                q7_not_recovered = True
        if q7_not_recovered and not q7_recovered:
            block_reasons.append("Q7 未恢复")

    # If we have explicit fail signals and no overriding pass, it's fail
    if m2_explicit_fail:
        m2_pass = False

    # Deduplicate
    seen = set()
    deduped = []
    for r in block_reasons:
        if r not in seen:
            seen.add(r)
            deduped.append(r)

    return m2_pass, deduped


def _get_last_mtime(paths: list[Path]) -> str:
    """Get the most recent mtime from a list of paths."""
    latest = 0.0
    for p in paths:
        try:
            if p.exists():
                mt = p.stat().st_mtime
                if mt > latest:
                    latest = mt
        except Exception:
            pass
    if latest > 0:
        return datetime.fromtimestamp(latest).strftime("%Y-%m-%d %H:%M:%S")
    return ""


def compute_runtime_decision(project_id: str, cfg: ProjectConfig, app_cfg: AppConfig) -> RuntimeDecision:
    """Compute full runtime decision for a project."""
    root = Path(cfg.root)
    decision = RuntimeDecision()

    # 1. Check tmux session and processes
    session = check_tmux(cfg.tmux_session)
    processes = check_processes()
    active_worker, is_writing_code = _detect_active_worker(processes)

    # 2. Parse M2/M3 status first (needed for state determination)
    m2_pass, block_reasons = _parse_m2_status(str(root))
    decision.m2_pass = m2_pass
    decision.m3_block_reason = block_reasons

    # 3. Determine runtime_state
    if not session.exists:
        decision.runtime_state = "STOPPED"
        decision.evidence.append(f"tmux session '{cfg.tmux_session}' does not exist")
        decision.explanation_zh = "tmux session 不存在，runtime 未启动。"
    elif active_worker:
        worker_state_map = {
            "supervisor": "RUNNING_SUPERVISOR",
            "builder": "RUNNING_BUILDER",
            "verifier": "RUNNING_VERIFIER",
            "diagnostician": "RUNNING_DIAGNOSTICIAN",
            "archivist": "RUNNING_ARCHIVIST",
        }
        decision.runtime_state = worker_state_map.get(active_worker, "READY_IDLE")
        decision.active_worker = active_worker
        decision.is_developing = True
        decision.is_writing_code = is_writing_code
        decision.evidence.append(f"active process detected: {active_worker}")
    else:
        decision.runtime_state = "READY_IDLE"
        decision.evidence.append("tmux exists but no active hermes worker")

    # 4. Determine stage — read CHECKPOINT, HANDOFF, RESUME_PROMPT comprehensively
    decision.current_stage = "M2"
    decision.target_stage = "M3"

    # Read CHECKPOINT.md for stage info
    cp = root / ".agent/CHECKPOINT.md"
    if cp.exists():
        text = _read_file_text(cp)
        text_lower = text.lower()
        if "phase a" in text_lower or "m2 finish gate" in text_lower or "m2_close_gate" in text_lower:
            decision.current_stage = "M2_CLOSE_GATE"
        elif "m3" in text_lower and ("allowed" in text_lower or "通过" in text_lower or "进入" in text_lower):
            if m2_pass and not block_reasons:
                decision.current_stage = "M3"

    # If M2 not passed, force current_stage to M2_CLOSE_GATE regardless of what CHECKPOINT says
    if not m2_pass or block_reasons:
        decision.current_stage = "M2_CLOSE_GATE"

    # 5. Gate status and M3 allowance
    if m2_pass and not block_reasons:
        decision.m3_allowed = True
        decision.gate_status = "PASSED"
        if not active_worker:
            decision.runtime_state = "M3_ALLOWED"
        decision.next_recommended_action = "运行 Supervisor 进入 M3"
    else:
        decision.m3_allowed = False
        decision.gate_status = "BLOCKED"
        if decision.runtime_state == "READY_IDLE":
            decision.runtime_state = "BLOCKED_BY_M2"
        # Build next recommended action
        actions = []
        if any("source_text_span" in r for r in block_reasons):
            actions.append("修复 source_text_span")
        if any("material_group" in r for r in block_reasons):
            actions.append("修复 material_group")
        if any("fallback" in r for r in block_reasons):
            actions.append("修复 fallback_failed")
        if any("Q7" in r for r in block_reasons):
            actions.append("恢复第 7 题")
        if not actions:
            actions.append("继续推进 M2")
        decision.next_recommended_action = "；".join(actions)

    # 6. Generate explanation_zh if not already set
    if not decision.explanation_zh:
        parts = []
        state_zh_map = {
            "RUNNING_SUPERVISOR": "Supervisor 正在调度",
            "RUNNING_BUILDER": "Builder 正在写代码",
            "RUNNING_VERIFIER": "Verifier 正在验收",
            "RUNNING_DIAGNOSTICIAN": "Diagnostician 正在诊断",
            "RUNNING_ARCHIVIST": "Archivist 正在归档",
            "READY_IDLE": "Runtime 在，但当前没有 agent 正在执行任务",
            "BLOCKED_BY_M2": "Runtime 在，但没有 agent 正在执行",
            "M3_ALLOWED": "M2 已通过，可以进入 M3",
            "ERROR_STUCK": "有 agent 进程，但日志超过 10 分钟未更新，疑似卡住",
            "STOPPED": "Runtime 未启动",
        }
        parts.append(state_zh_map.get(decision.runtime_state, ""))
        if not m2_pass:
            parts.append("M2 未通过")
        if block_reasons:
            parts.append("M3 被阻塞：" + "；".join(block_reasons[:3]))
        decision.explanation_zh = "。".join(p for p in parts if p) + "。"

    # 7. Stuck detection: no log update in 10 minutes but session exists
    log_paths = []
    for ld in cfg.log_dirs:
        log_dir = root / ld
        if log_dir.exists():
            for f in log_dir.glob("*.log"):
                log_paths.append(f)
    last_log = _get_last_mtime(log_paths)
    decision.last_log_updated_at = last_log

    if decision.is_developing and last_log:
        try:
            log_dt = datetime.strptime(last_log, "%Y-%m-%d %H:%M:%S")
            age_minutes = (datetime.now() - log_dt).total_seconds() / 60
            if age_minutes > 10:
                decision.runtime_state = "ERROR_STUCK"
                decision.evidence.append(f"no log update for {age_minutes:.0f} minutes")
                decision.explanation_zh = f"有 agent 进程，但日志超过 {age_minutes:.0f} 分钟未更新，疑似卡住。"
        except Exception:
            pass

    # 8. Last report and activity times
    report_paths = []
    for rd in cfg.report_dirs:
        rd_path = root / rd
        if rd_path.exists():
            for f in rd_path.glob("*"):
                if f.is_file():
                    report_paths.append(f)
    decision.last_report_updated_at = _get_last_mtime(report_paths)

    key_file_paths = [root / v for v in cfg.key_files.values()]
    decision.last_activity_at = _get_last_mtime(key_file_paths + report_paths)

    return decision


def get_latest_reports(root: str, report_dirs: list[str], key_reports: list[str], redactor: Redactor) -> list[dict]:
    """Get content summaries of key reports."""
    results = []
    seen = set()

    # Priority reports
    priority_names = [
        "CHECKPOINT.md", "HANDOFF.md", "RESUME_PROMPT.md",
        "final-report.md", "verifier-report.md", "builder-report.md",
        "diagnosis-report.md",
    ]

    # Add from key_reports
    for kr in key_reports:
        name = Path(kr).name
        if name not in priority_names:
            priority_names.append(name)

    # Also add debug reports
    extra_reports = [
        "debug/hermes/20260502-222819-M2-longrun/M2_CONTINUATION_FIX_REPORT.md",
        "debug/hermes/20260502-222819-M2-longrun/M2_CONTROLLED_RERUN_V2/before-after-comparison-v2.md",
    ]

    all_report_dirs = report_dirs + [".agent"]

    for name in priority_names:
        for rd in all_report_dirs:
            p = Path(root) / rd / name
            if p.exists() and str(p) not in seen:
                seen.add(str(p))
                content = _read_file_text(p, 3000)
                results.append({
                    "name": name,
                    "content_preview": redactor.redact(content),
                    "mtime_str": _mtime_str(p),
                    "size": p.stat().st_size,
                })
                break

    for extra in extra_reports:
        p = Path(root) / extra
        if p.exists() and str(p) not in seen:
            seen.add(str(p))
            content = _read_file_text(p, 3000)
            results.append({
                "name": p.name,
                "content_preview": redactor.redact(content),
                "mtime_str": _mtime_str(p),
                "size": p.stat().st_size,
            })

    return results


def get_activity_info(root: str, cfg: ProjectConfig) -> ActivityInfo:
    """Get recent activity information."""
    root_path = Path(root)

    # Scan report dirs
    report_paths = []
    for rd in cfg.report_dirs:
        rd_path = root_path / rd
        if rd_path.exists():
            for f in rd_path.glob("*"):
                if f.is_file():
                    report_paths.append(f)

    # Scan log dirs
    log_paths = []
    for ld in cfg.log_dirs:
        ld_path = root_path / ld
        if ld_path.exists():
            for f in ld_path.glob("*.log"):
                log_paths.append(f)

    # Scan key files
    key_paths = [root_path / v for v in cfg.key_files.values()]

    # Recent file changes
    all_files = report_paths + log_paths + key_paths
    recent = []
    for f in all_files:
        try:
            if f.exists():
                recent.append({
                    "name": f.name,
                    "path": str(f),
                    "mtime_str": _mtime_str(f),
                    "size": f.stat().st_size,
                })
        except Exception:
            pass
    recent.sort(key=lambda x: x.get("mtime_str", ""), reverse=True)

    return ActivityInfo(
        last_file_update=_get_last_mtime(key_paths),
        last_log_update=_get_last_mtime(log_paths),
        last_report_update=_get_last_mtime(report_paths),
        recent_file_changes=recent[:20],
    )


def collect_project(project_id: str, cfg: ProjectConfig, app_cfg: AppConfig) -> ProjectStatus:
    root = cfg.root
    tmux = check_tmux(cfg.tmux_session)
    processes = check_processes()
    reports = scan_reports(cfg.report_dirs, root)
    key_files = check_key_files(cfg.key_files, root)
    alerts: list[str] = []

    # Check for stuck sessions
    if not tmux.exists:
        alerts.append(f"tmux session '{cfg.tmux_session}' 不存在")

    # Read latest log
    latest_log = ""
    for ld in cfg.log_dirs:
        log_dir = Path(root) / ld
        if log_dir.exists():
            latest_files = sorted(log_dir.glob("*latest*"), key=lambda p: p.stat().st_mtime, reverse=True)
            if latest_files:
                latest_log = _read_tail(latest_files[0], 20)
                break
            all_logs = sorted(log_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
            if all_logs:
                latest_log = _read_tail(all_logs[0], 20)
                break

    redactor = Redactor(app_cfg.security)
    latest_log = redactor.redact(latest_log)

    # Detect stale reports
    for kf in key_files:
        if kf.exists and kf.mtime:
            age_hours = (datetime.now().timestamp() - kf.mtime) / 3600
            if age_hours > 12:
                alerts.append(f"{kf.name} 已过时 ({age_hours:.0f} 小时)")

    return ProjectStatus(
        project_id=project_id,
        name=cfg.name,
        root=root,
        tmux=tmux,
        processes=processes,
        recent_reports=reports,
        key_files=key_files,
        recent_logs=latest_log,
        alerts=alerts,
    )


def collect_gpu_info() -> GPUInfo:
    """Collect GPU information from rocm-smi and radeontop."""
    info = GPUInfo()

    # Try rocm-smi
    try:
        result = subprocess.run(
            ["rocm-smi", "--showmeminfo", "vram", "--json"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            info.rocm_smi_available = True
            info.available = True
            try:
                data = json.loads(result.stdout)
                # Parse rocm-smi JSON output
                for card_id, card_data in data.items():
                    if isinstance(card_data, dict):
                        info.name = card_data.get("Card series", card_data.get("GPU", ""))
                        total = card_data.get("Total Memory (B)", card_data.get("VRAM Total Memory (B)", 0))
                        used = card_data.get("Total Used Memory (B)", card_data.get("VRAM Total Used Memory (B)", 0))
                        if total:
                            info.vram_total_mb = int(total) // 1024 // 1024
                        if used:
                            info.vram_used_mb = int(used) // 1024 // 1024
                        if info.vram_total_mb > 0:
                            info.vram_usage_pct = round(info.vram_used_mb / info.vram_total_mb * 100, 1)
                        break
            except (json.JSONDecodeError, KeyError, ValueError):
                # Try text output parsing
                for line in result.stdout.splitlines():
                    ll = line.lower()
                    if "gpu" in ll or "radeon" in ll:
                        info.name = line.strip()[:100]
        else:
            info.error = "rocm-smi 返回错误"
    except FileNotFoundError:
        info.error = "rocm-smi 未安装"
    except Exception as e:
        info.error = f"rocm-smi 执行失败: {str(e)[:100]}"

    # Try radeontop
    try:
        result = subprocess.run(
            ["radeontop", "-d", "-", "-l", "1"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            info.radeontop_available = True
    except FileNotFoundError:
        pass
    except Exception:
        pass

    # Fallback: try /sys/class/drm
    if not info.available:
        try:
            for card_path in Path("/sys/class/drm").glob("card*"):
                vendor = card_path / "device" / "vendor"
                if vendor.exists():
                    vendor_id = vendor.read_text().strip()
                    if vendor_id == "0x1002":  # AMD
                        info.available = True
                        info.name = "AMD GPU (via sysfs)"
                        # Try to read VRAM info from sysfs
                        mem_info = card_path / "device" / "mem_info_vram_total"
                        if mem_info.exists():
                            info.vram_total_mb = int(mem_info.read_text().strip()) // 1024 // 1024
                        mem_used = card_path / "device" / "mem_info_vram_used"
                        if mem_used.exists():
                            info.vram_used_mb = int(mem_used.read_text().strip()) // 1024 // 1024
                        if info.vram_total_mb > 0:
                            info.vram_usage_pct = round(info.vram_used_mb / info.vram_total_mb * 100, 1)
                        break
        except Exception:
            pass

    return info


def collect_file_changes(project_id: str, cfg: ProjectConfig) -> list[FileChange]:
    """Collect recent file changes for a project."""
    root = Path(cfg.root)
    changes: list[FileChange] = []
    seen_paths: set[str] = set()

    # Scan report dirs
    for rd in cfg.report_dirs:
        rd_path = root / rd
        if rd_path.exists():
            for f in rd_path.iterdir():
                if f.is_file() and not f.name.startswith("."):
                    rel = str(f.relative_to(root))
                    if rel not in seen_paths:
                        seen_paths.add(rel)
                        changes.append(FileChange(
                            project_id=project_id,
                            file_path=rel,
                            mtime_str=_mtime_str(f),
                            change_type="report",
                        ))

    # Scan log dirs
    for ld in cfg.log_dirs:
        ld_path = root / ld
        if ld_path.exists():
            for f in ld_path.glob("*.log"):
                rel = str(f.relative_to(root))
                if rel not in seen_paths:
                    seen_paths.add(rel)
                    changes.append(FileChange(
                        project_id=project_id,
                        file_path=rel,
                        mtime_str=_mtime_str(f),
                        change_type="log",
                    ))

    # Key files
    for name, rel_path in cfg.key_files.items():
        f = root / rel_path
        if f.exists() and str(rel_path) not in seen_paths:
            seen_paths.add(rel_path)
            changes.append(FileChange(
                project_id=project_id,
                file_path=rel_path,
                mtime_str=_mtime_str(f),
                change_type="checkpoint" if "checkpoint" in name.lower() or "handoff" in name.lower() else "report",
            ))

    # Debug dir (if exists)
    debug_dir = root / "debug"
    if debug_dir.exists():
        for f in sorted(debug_dir.rglob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:20]:
            rel = str(f.relative_to(root))
            if rel not in seen_paths and ".env" not in rel:
                seen_paths.add(rel)
                changes.append(FileChange(
                    project_id=project_id,
                    file_path=rel,
                    mtime_str=_mtime_str(f),
                    change_type="debug",
                ))

    # Sort by mtime descending, limit to 100
    changes.sort(key=lambda c: c.mtime_str, reverse=True)
    return changes[:100]
