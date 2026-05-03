import aiosqlite
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "dashboard.db"


async def get_db() -> aiosqlite.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = await aiosqlite.connect(str(DB_PATH))
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA busy_timeout=5000")
    return db


async def init_db():
    db = await get_db()
    try:
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS run_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT NOT NULL,
                worker TEXT NOT NULL,
                command TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                status TEXT DEFAULT 'sent',
                output TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT NOT NULL,
                level TEXT NOT NULL,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                acknowledged INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS timeline (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT NOT NULL,
                action TEXT NOT NULL,
                worker TEXT DEFAULT '',
                prompt_file TEXT DEFAULT '',
                exit_code TEXT DEFAULT '',
                report_path TEXT DEFAULT '',
                timestamp TEXT NOT NULL
            );
        """)
        await db.commit()
    finally:
        await db.close()


async def insert_run(project_id: str, worker: str, command: str, timestamp: str, status: str = "sent"):
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO run_history (project_id, worker, command, timestamp, status) VALUES (?,?,?,?,?)",
            (project_id, worker, command, timestamp, status),
        )
        await db.commit()
    finally:
        await db.close()


async def get_runs(project_id: str | None = None, limit: int = 50) -> list[dict]:
    db = await get_db()
    try:
        if project_id:
            cursor = await db.execute(
                "SELECT id, project_id, worker, command, timestamp, status, output FROM run_history WHERE project_id=? ORDER BY id DESC LIMIT ?",
                (project_id, limit),
            )
        else:
            cursor = await db.execute(
                "SELECT id, project_id, worker, command, timestamp, status, output FROM run_history ORDER BY id DESC LIMIT ?",
                (limit,),
            )
        rows = await cursor.fetchall()
        return [
            {"id": r[0], "project_id": r[1], "worker": r[2], "command": r[3], "timestamp": r[4], "status": r[5], "output": r[6]}
            for r in rows
        ]
    finally:
        await db.close()


async def insert_alert(project_id: str, level: str, message: str, timestamp: str):
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO alerts (project_id, level, message, timestamp) VALUES (?,?,?,?)",
            (project_id, level, message, timestamp),
        )
        await db.commit()
    finally:
        await db.close()


async def get_alerts(project_id: str | None = None, limit: int = 100) -> list[dict]:
    db = await get_db()
    try:
        if project_id:
            cursor = await db.execute(
                "SELECT id, project_id, level, message, timestamp, acknowledged FROM alerts WHERE project_id=? ORDER BY id DESC LIMIT ?",
                (project_id, limit),
            )
        else:
            cursor = await db.execute(
                "SELECT id, project_id, level, message, timestamp, acknowledged FROM alerts ORDER BY id DESC LIMIT ?",
                (limit,),
            )
        rows = await cursor.fetchall()
        return [
            {"id": r[0], "project_id": r[1], "level": r[2], "message": r[3], "timestamp": r[4], "acknowledged": bool(r[5])}
            for r in rows
        ]
    finally:
        await db.close()


async def acknowledge_alert(alert_id: int):
    db = await get_db()
    try:
        await db.execute("UPDATE alerts SET acknowledged=1 WHERE id=?", (alert_id,))
        await db.commit()
    finally:
        await db.close()


async def insert_timeline(project_id: str, action: str, worker: str = "", prompt_file: str = "",
                          exit_code: str = "", report_path: str = "", timestamp: str = ""):
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO timeline (project_id, action, worker, prompt_file, exit_code, report_path, timestamp) VALUES (?,?,?,?,?,?,?)",
            (project_id, action, worker, prompt_file, exit_code, report_path, timestamp),
        )
        await db.commit()
    finally:
        await db.close()


async def get_timeline(project_id: str | None = None, limit: int = 50) -> list[dict]:
    db = await get_db()
    try:
        if project_id:
            cursor = await db.execute(
                "SELECT id, project_id, action, worker, prompt_file, exit_code, report_path, timestamp FROM timeline WHERE project_id=? ORDER BY id DESC LIMIT ?",
                (project_id, limit),
            )
        else:
            cursor = await db.execute(
                "SELECT id, project_id, action, worker, prompt_file, exit_code, report_path, timestamp FROM timeline ORDER BY id DESC LIMIT ?",
                (limit,),
            )
        rows = await cursor.fetchall()
        return [
            {"id": r[0], "project_id": r[1], "action": r[2], "worker": r[3],
             "prompt_file": r[4], "exit_code": r[5], "report_path": r[6], "timestamp": r[7]}
            for r in rows
        ]
    finally:
        await db.close()
