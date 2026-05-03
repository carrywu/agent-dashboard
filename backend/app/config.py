import yaml
from pathlib import Path
from pydantic import BaseModel


class ProjectConfig(BaseModel):
    name: str
    root: str
    tmux_session: str
    orchestrator: str
    workers: list[str]
    agent_dir: str = ".agent"
    report_dirs: list[str] = []
    log_dirs: list[str] = []
    key_files: dict[str, str] = {}
    key_reports: list[str] = []
    m_stages: bool = False
    card_type: str = "generic"


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8765
    token: str = "dashboard-local-token-2026"


class SecurityConfig(BaseModel):
    redact_patterns: list[str] = []
    blocked_commands: list[str] = []
    allowed_commands: list[str] = []
    never_read: list[str] = []


class AppConfig(BaseModel):
    projects: dict[str, ProjectConfig]
    server: ServerConfig
    security: SecurityConfig


def load_config(path: str | Path | None = None) -> AppConfig:
    if path is None:
        path = Path(__file__).resolve().parent.parent.parent / "projects.yaml"
    path = Path(path)
    with open(path) as f:
        raw = yaml.safe_load(f)
    return AppConfig(
        projects={k: ProjectConfig(**v) for k, v in raw.get("projects", {}).items()},
        server=ServerConfig(**raw.get("server", {})),
        security=SecurityConfig(**raw.get("security", {})),
    )
