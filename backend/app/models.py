from pydantic import BaseModel
from datetime import datetime


class TmuxWindow(BaseModel):
    name: str
    index: int
    active: bool = False
    pane_command: str = ""
    pane_current_path: str = ""


class TmuxSession(BaseModel):
    name: str
    exists: bool
    windows: list[TmuxWindow] = []
    active_window: str = ""


class ProcessInfo(BaseModel):
    pid: int
    name: str
    cmdline: str
    cpu_percent: float = 0.0
    memory_mb: float = 0.0


class ReportFile(BaseModel):
    path: str
    name: str
    size: int
    mtime: float
    mtime_str: str


class KeyFileStatus(BaseModel):
    name: str
    path: str
    exists: bool
    mtime: float | None = None
    mtime_str: str = ""


class ProjectStatus(BaseModel):
    project_id: str
    name: str
    root: str
    tmux: TmuxSession
    processes: list[ProcessInfo] = []
    recent_reports: list[ReportFile] = []
    key_files: list[KeyFileStatus] = []
    recent_logs: str = ""
    m_stage: str = ""
    m2_pass: bool | None = None
    alerts: list[str] = []


class ExamCard(BaseModel):
    current_m_stage: str = ""
    m2_pass: bool | None = None
    q7_recovered: bool | None = None
    source_text_span_coverage: str = ""
    material_group_coverage: str = ""
    fallback_failed_count: int = 0
    question_number_gap: bool | None = None
    latest_reports: dict[str, str] = {}


class RunRecord(BaseModel):
    id: int | None = None
    project_id: str
    worker: str
    command: str
    timestamp: str
    status: str = "sent"
    output: str = ""


class Alert(BaseModel):
    id: int | None = None
    project_id: str
    level: str  # info, warn, error
    message: str
    timestamp: str
    acknowledged: bool = False


class RuntimeDecision(BaseModel):
    runtime_state: str = "READY_IDLE"
    active_worker: str = ""
    is_developing: bool = False
    is_writing_code: bool = False
    current_stage: str = ""
    target_stage: str = ""
    gate_status: str = ""
    m2_pass: bool = False
    m3_allowed: bool = False
    m3_block_reason: list[str] = []
    next_recommended_action: str = ""
    last_activity_at: str = ""
    last_report_updated_at: str = ""
    last_log_updated_at: str = ""
    evidence: list[str] = []
    explanation_zh: str = ""


class ReportSummary(BaseModel):
    name: str
    content_preview: str = ""
    mtime_str: str = ""
    size: int = 0


class ActivityInfo(BaseModel):
    last_file_update: str = ""
    last_log_update: str = ""
    last_report_update: str = ""
    recent_file_changes: list[dict] = []


class GPUInfo(BaseModel):
    available: bool = False
    name: str = ""
    rocm_smi_available: bool = False
    radeontop_available: bool = False
    vram_total_mb: int = 0
    vram_used_mb: int = 0
    vram_usage_pct: float = 0.0
    error: str = ""


class FileChange(BaseModel):
    project_id: str = ""
    file_path: str = ""
    mtime_str: str = ""
    change_type: str = ""  # report / log / debug / checkpoint
