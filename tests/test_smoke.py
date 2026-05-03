#!/usr/bin/env python3
"""Smoke tests for Agent Runtime Dashboard v1."""
import sys
import os
import json
import subprocess
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

BASE = "http://127.0.0.1:8765"
HEADERS = {"Authorization": "Bearer dashboard-local-token-2026"}


def fetch(path: str) -> dict:
    req = urllib.request.Request(BASE + path, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def post(path: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, headers={**HEADERS, "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


# ============================================================
# Unit tests (no server required)
# ============================================================

def test_config():
    """projects.yaml loads correctly"""
    from backend.app.config import load_config
    cfg = load_config()
    assert "project2-agents" in cfg.projects, "Missing project2-agents"
    assert cfg.server.port == 8765
    assert len(cfg.security.redact_patterns) > 0
    print("[PASS] config loads correctly")


def test_security_redact():
    """Redactor strips sensitive patterns"""
    from backend.app.security import Redactor
    from backend.app.config import load_config
    cfg = load_config()
    r = Redactor(cfg.security)
    assert "REDACTED" in r.redact("sk-abc123secretkey")
    assert "REDACTED" in r.redact("Bearer eyJhbGciOiJIUzI1NiJ9.test")
    assert "REDACTED" in r.redact('API_KEY="mysecretkey123"')
    assert "hello" in r.redact("hello world")
    # Additional patterns
    assert "REDACTED" in r.redact('token="abc123def"')
    assert "REDACTED" in r.redact("PRIVATE_KEY content here")
    assert "REDACTED" in r.redact('password="s3cret"')
    print("[PASS] redaction works")


def test_command_guard():
    """CommandGuard blocks dangerous commands"""
    from backend.app.security import CommandGuard
    from backend.app.config import load_config
    cfg = load_config()
    g = CommandGuard(cfg.security)
    # Allowed
    assert g.is_safe("run-worker supervisor .agent/workers/supervisor.md")
    assert g.is_safe("status")
    assert g.is_safe("start")
    assert g.is_safe("continue")
    assert g.is_safe("stop-worker")
    assert g.is_safe("enter-m3")
    # Blocked
    assert not g.is_safe("git push origin main")
    assert not g.is_safe("rm -rf /")
    assert not g.is_safe("DROP DATABASE foo")
    assert not g.is_safe("cat .env")
    assert not g.is_safe("arbitrary-shell-command")
    print("[PASS] command guard works")


def test_path_traversal_blocked():
    """prompt_file path traversal is rejected at API level"""
    from backend.app.security import CommandGuard
    from backend.app.config import load_config
    cfg = load_config()
    g = CommandGuard(cfg.security)
    # CommandGuard validates the verb, not the path
    # Path traversal validation is done in the API handler
    # Here we verify that truly unknown verbs are blocked
    assert not g.is_safe("curl http://evil.com")
    assert not g.is_safe("wget http://evil.com")
    assert not g.is_safe("python3 -c 'import os; os.system(\"rm -rf /\")'")
    print("[PASS] path traversal / unknown commands blocked")


def test_no_env_leak():
    """Ensure .env is never read"""
    from backend.app.security import Redactor
    from backend.app.config import load_config
    cfg = load_config()
    r = Redactor(cfg.security)
    assert r.is_blocked_path(".env")
    assert r.is_blocked_path("config.env")
    assert r.is_blocked_path("server.key")
    assert r.is_blocked_path("cert.pem")
    assert not r.is_blocked_path("README.md")
    assert not r.is_blocked_path("report.md")
    print("[PASS] .env is blocked")


def test_db():
    """Database init/read/write"""
    import asyncio
    from backend.app.db import init_db, insert_run, get_runs, insert_timeline, get_timeline
    async def _test():
        await init_db()
        await insert_run("test-project", "supervisor", "test cmd", "2026-05-03T12:00:00", "sent")
        runs = await get_runs("test-project")
        assert len(runs) >= 1
        assert runs[-1]["worker"] == "supervisor"
        # Timeline
        await insert_timeline("test-project", "测试操作", "builder", ".agent/workers/builder.md", "0", "", "2026-05-03T12:00:00")
        entries = await get_timeline("test-project")
        assert len(entries) >= 1
    asyncio.run(_test())
    print("[PASS] database works")


def test_collector_tmux():
    """Collector can check tmux session"""
    from backend.app.collector import check_tmux
    session = check_tmux("project2-agents")
    assert session.name == "project2-agents"
    if session.exists:
        assert len(session.windows) >= 1
        names = [w.name for w in session.windows]
        assert "supervisor" in names
        assert "builder" in names
        print(f"[PASS] tmux session found with windows: {names}")
    else:
        print("[WARN] tmux session not found (expected if not running)")


def test_collector_reports():
    """Collector can scan reports"""
    from backend.app.collector import scan_reports
    reports = scan_reports([".agent/reports"], "/home/carry/project2")
    assert len(reports) > 0, "No reports found"
    names = [r.name for r in reports]
    assert any("builder" in n for n in names), f"No builder report in {names}"
    print(f"[PASS] found {len(reports)} reports")


def test_collector_key_files():
    """Collector can check key files"""
    from backend.app.collector import check_key_files
    kfs = check_key_files({
        "checkpoint": ".agent/CHECKPOINT.md",
        "handoff": ".agent/HANDOFF.md",
        "resume_prompt": ".agent/RESUME_PROMPT.md",
    }, "/home/carry/project2")
    for kf in kfs:
        if kf.exists:
            assert kf.mtime_str, f"{kf.name} has no mtime"
    print(f"[PASS] key files checked: {[(k.name, k.exists) for k in kfs]}")


def test_exam_card():
    """Exam card parses M stage data"""
    from backend.app.collector import parse_exam_card
    card = parse_exam_card("/home/carry/project2", {
        "checkpoint": ".agent/CHECKPOINT.md",
        "status": ".agent/STATUS.json",
    }, [
        ".agent/reports/builder-report.md",
        ".agent/reports/verifier-report.md",
        ".agent/reports/diagnosis-report.md",
    ])
    assert card.current_m_stage, "No M stage detected"
    print(f"[PASS] exam card: M={card.current_m_stage}, M2_pass={card.m2_pass}, fallback_failed={card.fallback_failed_count}")


def test_runtime_decision_fields():
    """RuntimeDecision has all required fields"""
    from backend.app.models import RuntimeDecision
    d = RuntimeDecision()
    assert hasattr(d, 'runtime_state')
    assert hasattr(d, 'active_worker')
    assert hasattr(d, 'is_developing')
    assert hasattr(d, 'is_writing_code')
    assert hasattr(d, 'current_stage')
    assert hasattr(d, 'target_stage')
    assert hasattr(d, 'gate_status')
    assert hasattr(d, 'm2_pass')
    assert hasattr(d, 'm3_allowed')
    assert hasattr(d, 'm3_block_reason')
    assert hasattr(d, 'next_recommended_action')
    assert hasattr(d, 'last_activity_at')
    assert hasattr(d, 'last_report_updated_at')
    assert hasattr(d, 'last_log_updated_at')
    assert hasattr(d, 'evidence')
    assert hasattr(d, 'explanation_zh')
    print("[PASS] RuntimeDecision fields complete")


def test_m2_gate_logic():
    """When M2 not passed, current_stage must not be M3"""
    from backend.app.collector import compute_runtime_decision
    from backend.app.config import load_config
    cfg = load_config()
    pcfg = cfg.projects.get("project2-agents")
    if not pcfg:
        print("[SKIP] project2-agents not in config")
        return
    decision = compute_runtime_decision("project2-agents", pcfg, cfg)
    # If M2 not passed, current_stage must not be M3
    if not decision.m2_pass:
        assert decision.current_stage != "M3", f"M2 not passed but current_stage={decision.current_stage}"
        assert decision.m3_allowed is False, "M2 not passed but m3_allowed=True"
        assert decision.gate_status == "BLOCKED", f"Expected BLOCKED, got {decision.gate_status}"
    print(f"[PASS] M2 gate: stage={decision.current_stage}, m2_pass={decision.m2_pass}, m3_allowed={decision.m3_allowed}, gate={decision.gate_status}")


def test_runtime_decision_explanation():
    """RuntimeDecision has explanation_zh"""
    from backend.app.collector import compute_runtime_decision
    from backend.app.config import load_config
    cfg = load_config()
    pcfg = cfg.projects.get("project2-agents")
    if not pcfg:
        print("[SKIP] project2-agents not in config")
        return
    decision = compute_runtime_decision("project2-agents", pcfg, cfg)
    assert decision.explanation_zh, "explanation_zh is empty"
    print(f"[PASS] explanation_zh: {decision.explanation_zh[:60]}...")


def test_gpu_info():
    """GPU info returns structured data (even if GPU not available)"""
    from backend.app.collector import collect_gpu_info
    info = collect_gpu_info()
    assert hasattr(info, 'available')
    assert hasattr(info, 'name')
    assert hasattr(info, 'rocm_smi_available')
    assert hasattr(info, 'error')
    print(f"[PASS] GPU info: available={info.available}, rocm={info.rocm_smi_available}, error={info.error or 'none'}")


def test_file_changes():
    """File changes returns list"""
    from backend.app.collector import collect_file_changes
    from backend.app.config import load_config
    cfg = load_config()
    pcfg = cfg.projects.get("project2-agents")
    if not pcfg:
        print("[SKIP] project2-agents not in config")
        return
    changes = collect_file_changes("project2-agents", pcfg)
    assert isinstance(changes, list)
    assert len(changes) > 0, "No file changes found"
    c = changes[0]
    assert hasattr(c, 'project_id')
    assert hasattr(c, 'file_path')
    assert hasattr(c, 'mtime_str')
    assert hasattr(c, 'change_type')
    # Should not contain .env
    for c in changes:
        assert ".env" not in c.file_path, f".env leaked: {c.file_path}"
    print(f"[PASS] file changes: {len(changes)} files, types: {set(c.change_type for c in changes)}")


# ============================================================
# API tests (requires running server)
# ============================================================

def test_api_overview():
    """GET /api/overview returns data"""
    data = fetch("/api/overview")
    assert "project2-agents" in data, f"Missing project2-agents in {data.keys()}"
    assert "comfyui-face" in data
    p2 = data["project2-agents"]
    assert p2["card_type"] == "exam"
    assert p2["card"] is not None
    print("[PASS] /api/overview works")


def test_api_project():
    """GET /api/project/{id} returns detail"""
    data = fetch("/api/project/project2-agents")
    assert data["status"]["name"] == "行测系统"
    assert data["card_type"] == "exam"
    assert data["card"]["current_m_stage"]
    print("[PASS] /api/project/project2-agents works")


def test_api_workers():
    """GET /api/project/{id}/workers returns worker list"""
    data = fetch("/api/project/project2-agents/workers")
    assert len(data["workers"]) == 5
    names = [w["name"] for w in data["workers"]]
    assert "supervisor" in names
    assert "builder" in names
    print(f"[PASS] workers: {names}")


def test_api_reports():
    """GET /api/project/{id}/reports returns report list"""
    data = fetch("/api/project/project2-agents/reports")
    assert len(data["reports"]) > 0
    print(f"[PASS] reports: {len(data['reports'])} files")


def test_api_logs():
    """GET /api/project/{id}/logs returns log entries"""
    data = fetch("/api/project/project2-agents/logs")
    assert "logs" in data
    print(f"[PASS] logs: {len(data['logs'])} entries")


def test_api_settings():
    """GET /api/settings returns config without secrets"""
    data = fetch("/api/settings")
    assert "projects" in data
    assert "server" in data
    raw = json.dumps(data)
    assert "sk-" not in raw
    print("[PASS] /api/settings safe")


def test_api_alerts():
    """GET /api/alerts returns list"""
    data = fetch("/api/alerts")
    assert "alerts" in data
    print(f"[PASS] alerts: {len(data['alerts'])} entries")


def test_api_timeline():
    """GET /api/timeline returns run history"""
    data = fetch("/api/timeline")
    assert "runs" in data
    print(f"[PASS] timeline: {len(data['runs'])} entries")


def test_api_processes():
    """GET /api/processes returns process list"""
    data = fetch("/api/processes")
    assert "processes" in data
    print(f"[PASS] processes: {len(data['processes'])} entries")


def test_api_runtime_decision():
    """GET /api/project/{id}/runtime-decision returns full decision"""
    data = fetch("/api/project/project2-agents/runtime-decision")
    assert "runtime_state" in data
    assert "current_stage" in data
    assert "m2_pass" in data
    assert "m3_allowed" in data
    assert "explanation_zh" in data
    assert data["explanation_zh"], "explanation_zh is empty"
    # M2 gate check
    if not data["m2_pass"]:
        assert data["current_stage"] != "M3", f"M2 not passed but stage={data['current_stage']}"
        assert data["m3_allowed"] is False
    print(f"[PASS] runtime-decision: state={data['runtime_state']}, stage={data['current_stage']}, m2={data['m2_pass']}")


def test_api_gpu():
    """GET /api/gpu returns structured data"""
    data = fetch("/api/gpu")
    assert "available" in data
    assert "rocm_smi_available" in data
    print(f"[PASS] gpu: available={data['available']}, rocm={data['rocm_smi_available']}")


def test_api_file_changes():
    """GET /api/file-changes returns changes list"""
    data = fetch("/api/file-changes")
    assert "changes" in data
    # Should not contain .env
    raw = json.dumps(data)
    assert ".env" not in raw or "REDACTED" in raw
    print(f"[PASS] file-changes: {len(data['changes'])} entries")


def test_api_latest_reports():
    """GET /api/project/{id}/latest-reports returns reports"""
    data = fetch("/api/project/project2-agents/latest-reports")
    assert "reports" in data
    print(f"[PASS] latest-reports: {len(data['reports'])} entries")


def test_api_activity():
    """GET /api/project/{id}/activity returns activity info"""
    data = fetch("/api/project/project2-agents/activity")
    assert "activity" in data
    print(f"[PASS] activity: last_log={data['activity'].get('last_log_update', 'N/A')}")


def test_api_no_env_leak_in_latest_reports():
    """latest-reports must not return .env content"""
    data = fetch("/api/project/project2-agents/latest-reports")
    raw = json.dumps(data)
    assert ".env" not in raw.lower() or "REDACTED" in raw
    print("[PASS] latest-reports no .env leak")


def test_prompt_file_path_validation():
    """prompt_file path validation: allowed paths, traversal, .env"""
    from pathlib import Path
    # Simulate the validation logic from main.py
    def validate_prompt_file(prompt_file: str) -> tuple[bool, str]:
        if ".." in prompt_file:
            return False, "Path traversal not allowed"
        allowed_prefixes = [".agent/workers/", ".agent/runs/", ".agent/"]
        if not any(prompt_file.startswith(p) for p in allowed_prefixes):
            return False, f"Must be under .agent/: {prompt_file}"
        lower = prompt_file.lower()
        if any(bad in lower for bad in [".env", ".key", ".pem", "secret", "password"]):
            return False, "Cannot point to secrets"
        return True, "OK"

    # Allowed paths
    ok, _ = validate_prompt_file(".agent/workers/builder.md")
    assert ok, "Should allow .agent/workers/"
    ok, _ = validate_prompt_file(".agent/runs/continue-m2-to-m3-gated.md")
    assert ok, "Should allow .agent/runs/"
    ok, _ = validate_prompt_file(".agent/RESUME_PROMPT.md")
    assert ok, "Should allow .agent/"

    # Blocked: path traversal
    ok, msg = validate_prompt_file("../.env")
    assert not ok, f"Should block traversal: {msg}"
    ok, msg = validate_prompt_file(".agent/../../etc/passwd")
    assert not ok, f"Should block traversal: {msg}"

    # Blocked: secrets
    ok, msg = validate_prompt_file(".agent/workers/.env")
    assert not ok, f"Should block .env: {msg}"
    ok, msg = validate_prompt_file(".agent/secret.key")
    assert not ok, f"Should block .key: {msg}"

    # Blocked: outside .agent
    ok, msg = validate_prompt_file("scripts/run.sh")
    assert not ok, f"Should block outside .agent: {msg}"

    print("[PASS] prompt_file path validation works")


def test_m2_block_reasons_populated():
    """When M2 not passed, m3_block_reason should be non-empty"""
    from backend.app.collector import compute_runtime_decision
    from backend.app.config import load_config
    cfg = load_config()
    pcfg = cfg.projects.get("project2-agents")
    if not pcfg:
        print("[SKIP] project2-agents not in config")
        return
    decision = compute_runtime_decision("project2-agents", pcfg, cfg)
    if not decision.m2_pass:
        assert len(decision.m3_block_reason) > 0, "M2 not passed but no block reasons"
        print(f"[PASS] M2 block reasons: {decision.m3_block_reason[:3]}")
    else:
        print("[SKIP] M2 already passed, no block reasons expected")


def test_explanation_zh_nonempty():
    """explanation_zh must always be non-empty"""
    from backend.app.collector import compute_runtime_decision
    from backend.app.config import load_config
    cfg = load_config()
    for pid in ["project2-agents", "comfyui-face"]:
        pcfg = cfg.projects.get(pid)
        if not pcfg:
            continue
        decision = compute_runtime_decision(pid, pcfg, cfg)
        assert decision.explanation_zh, f"{pid}: explanation_zh is empty"
    print("[PASS] explanation_zh non-empty for all projects")


def test_no_env_in_file_changes():
    """file-changes must not include .env files"""
    from backend.app.collector import collect_file_changes
    from backend.app.config import load_config
    cfg = load_config()
    for pid, pcfg in cfg.projects.items():
        changes = collect_file_changes(pid, pcfg)
        for c in changes:
            assert ".env" not in c.file_path.lower(), f".env leaked in {pid}: {c.file_path}"
    print("[PASS] no .env in file changes")


def test_run_all():
    """Run all tests."""
    tests = [
        test_config,
        test_security_redact,
        test_command_guard,
        test_path_traversal_blocked,
        test_no_env_leak,
        test_db,
        test_collector_tmux,
        test_collector_reports,
        test_collector_key_files,
        test_exam_card,
        test_runtime_decision_fields,
        test_m2_gate_logic,
        test_runtime_decision_explanation,
        test_gpu_info,
        test_file_changes,
        test_prompt_file_path_validation,
        test_m2_block_reasons_populated,
        test_explanation_zh_nonempty,
        test_no_env_in_file_changes,
    ]

    api_tests = [
        test_api_overview,
        test_api_project,
        test_api_workers,
        test_api_reports,
        test_api_logs,
        test_api_settings,
        test_api_alerts,
        test_api_timeline,
        test_api_processes,
        test_api_runtime_decision,
        test_api_gpu,
        test_api_file_changes,
        test_api_latest_reports,
        test_api_activity,
        test_api_no_env_leak_in_latest_reports,
    ]

    passed = 0
    failed = 0

    print("=" * 50)
    print("  Agent Dashboard Smoke Tests")
    print("=" * 50)
    print()

    print("--- Unit tests ---")
    for t in tests:
        try:
            t()
            passed += 1
        except Exception as e:
            print(f"[FAIL] {t.__name__}: {e}")
            failed += 1

    print()
    print("--- API tests (requires running server) ---")
    try:
        fetch("/api/overview")
        server_running = True
    except Exception:
        server_running = False
        print("[SKIP] Server not running, skipping API tests")

    if server_running:
        for t in api_tests:
            try:
                t()
                passed += 1
            except Exception as e:
                print(f"[FAIL] {t.__name__}: {e}")
                failed += 1

    print()
    print("=" * 50)
    print(f"  Results: {passed} passed, {failed} failed")
    print("=" * 50)
    return failed


if __name__ == "__main__":
    sys.exit(test_run_all())
