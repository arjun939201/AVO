import sqlite3
import json
from pathlib import Path
from typing import List, Dict, Any

DB_PATH = Path("operator.db").resolve()


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                tool_logs TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def save_message(
    session_id: str, role: str, content: str, tool_logs: List[Dict[str, Any]] | None = None
) -> None:
    logs_json = json.dumps(tool_logs or [])
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, content, tool_logs) VALUES (?, ?, ?, ?)",
            (session_id, role, content, logs_json),
        )
        conn.commit()


def get_history(session_id: str, limit: int = 30) -> List[Dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT role, content, tool_logs, created_at
            FROM messages
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
    result = []
    for r in reversed(rows):
        result.append(
            {
                "role": r["role"],
                "content": r["content"],
                "tool_logs": json.loads(r["tool_logs"] or "[]"),
                "created_at": r["created_at"],
            }
        )
    return result


def clear_history(session_id: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        conn.commit()
