import re
import time
import secrets
from pathlib import Path
from .config import SecurityConfig


class Redactor:
    def __init__(self, cfg: SecurityConfig):
        self._patterns = [re.compile(p, re.IGNORECASE) for p in cfg.redact_patterns]
        self._never_read = cfg.never_read

    def redact(self, text: str) -> str:
        for pat in self._patterns:
            text = pat.sub("[REDACTED]", text)
        return text

    def is_blocked_path(self, path: str | Path) -> bool:
        p = Path(path).name
        for pattern in self._never_read:
            if pattern.startswith("*"):
                if p.endswith(pattern[1:]):
                    return True
            elif p == pattern:
                return True
        return False


class CommandGuard:
    def __init__(self, cfg: SecurityConfig):
        self._blocked = cfg.blocked_commands
        self._allowed = cfg.allowed_commands

    def is_safe(self, cmd: str) -> bool:
        cmd_lower = cmd.lower().strip()
        for b in self._blocked:
            if b.lower() in cmd_lower:
                return False
        parts = cmd_lower.split()
        if not parts:
            return False
        verb = parts[0]
        return verb in self._allowed


class TokenAuth:
    def __init__(self, token: str):
        self._token = token

    def verify(self, token: str) -> bool:
        return secrets.compare_digest(token, self._token)
