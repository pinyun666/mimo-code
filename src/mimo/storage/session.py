"""会话持久化 — SQLite 存储对话历史，退出后恢复."""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from datetime import datetime

from ..config import settings


@dataclass
class StoredMessage:
    role: str
    content: str  # JSON string for image content


@dataclass
class Session:
    id: str
    created_at: str
    updated_at: str
    messages: list[StoredMessage] = field(default_factory=list)
    model: str = ""
    summary: str = ""


class SessionStore:
    """SQLite 会话存储."""

    def __init__(self, db_path: str | Path | None = None):
        if db_path is None:
            db_dir = Path.home() / ".mimo"
            db_dir.mkdir(parents=True, exist_ok=True)
            db_path = db_dir / "sessions.db"
        self.db_path = Path(db_path)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    model TEXT DEFAULT '',
                    summary TEXT DEFAULT ''
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS kv_store (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            conn.commit()

    # ── 会话 CRUD ──────────────────────────────────────

    def create_session(self, model: str = "") -> Session:
        sid = datetime.now().strftime("%Y%m%d_%H%M%S")
        now = datetime.now().isoformat()
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                "INSERT INTO sessions (id, created_at, updated_at, model) VALUES (?, ?, ?, ?)",
                (sid, now, now, model),
            )
            conn.commit()
        return Session(id=sid, created_at=now, updated_at=now, model=model)

    def get_session(self, session_id: str) -> Optional[Session]:
        with sqlite3.connect(str(self.db_path)) as conn:
            row = conn.execute(
                "SELECT id, created_at, updated_at, model, summary FROM sessions WHERE id=?",
                (session_id,),
            ).fetchone()
            if not row:
                return None
            msgs = conn.execute(
                "SELECT role, content FROM messages WHERE session_id=? ORDER BY id",
                (session_id,),
            ).fetchall()
        return Session(
            id=row[0],
            created_at=row[1],
            updated_at=row[2],
            model=row[3],
            summary=row[4] or "",
            messages=[StoredMessage(role=m[0], content=m[1]) for m in msgs],
        )

    def list_sessions(self, limit: int = 10) -> list[Session]:
        with sqlite3.connect(str(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT id, created_at, updated_at, model, summary FROM sessions ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            Session(
                id=r[0], created_at=r[1], updated_at=r[2],
                model=r[3], summary=r[4] or "",
            )
            for r in rows
        ]

    def save_messages(self, session_id: str, messages: list[dict]) -> None:
        """保存消息列表."""
        now = datetime.now().isoformat()
        with sqlite3.connect(str(self.db_path)) as conn:
            # 删除旧消息
            conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
            # 插入新消息
            for i, msg in enumerate(messages):
                role = str(msg.get("role", "user"))
                content = msg.get("content", "")
                if isinstance(content, list):
                    content = json.dumps(content, ensure_ascii=False)
                conn.execute(
                    "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
                    (session_id, role, str(content)),
                )
            conn.execute(
                "UPDATE sessions SET updated_at=? WHERE id=?",
                (now, session_id),
            )
            conn.commit()

    def delete_session(self, session_id: str) -> None:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
            conn.execute("DELETE FROM sessions WHERE id=?", (session_id,))
            conn.commit()

    # ── Key-Value 存储 ─────────────────────────────────

    def set_kv(self, key: str, value: str) -> None:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO kv_store (key, value) VALUES (?, ?)",
                (key, value),
            )
            conn.commit()

    def get_kv(self, key: str, default: str = "") -> str:
        with sqlite3.connect(str(self.db_path)) as conn:
            row = conn.execute(
                "SELECT value FROM kv_store WHERE key=?", (key,)
            ).fetchone()
        return row[0] if row else default


# 全局单例
_store: Optional[SessionStore] = None


def get_store() -> SessionStore:
    global _store
    if _store is None:
        _store = SessionStore()
    return _store
