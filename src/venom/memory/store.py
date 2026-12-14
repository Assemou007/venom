"""Mémoire persistante : historique de conversation + faits durables (SQLite/FTS5)."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session, id);

CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL UNIQUE,
    value TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(
    key, value, content='facts', content_rowid='id'
);
CREATE TRIGGER IF NOT EXISTS facts_ai AFTER INSERT ON facts BEGIN
    INSERT INTO facts_fts(rowid, key, value) VALUES (new.id, new.key, new.value);
END;
CREATE TRIGGER IF NOT EXISTS facts_ad AFTER DELETE ON facts BEGIN
    INSERT INTO facts_fts(facts_fts, rowid, key, value)
    VALUES ('delete', old.id, old.key, old.value);
END;
CREATE TRIGGER IF NOT EXISTS facts_au AFTER UPDATE ON facts BEGIN
    INSERT INTO facts_fts(facts_fts, rowid, key, value)
    VALUES ('delete', old.id, old.key, old.value);
    INSERT INTO facts_fts(rowid, key, value) VALUES (new.id, new.key, new.value);
END;
"""


class MemoryStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.has_fts = False
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            try:
                conn.executescript(FTS_SCHEMA)
                self.has_fts = True
            except sqlite3.OperationalError:
                # FTS5 absent : la recherche retombera sur LIKE.
                self.has_fts = False

    # ------------------------------------------------------------------ messages

    def add_message(self, session: str, role: str, content: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages(session, role, content) VALUES (?, ?, ?)",
                (session, role, content),
            )

    def history(self, session: str, limit: int = 20) -> list[dict[str, str]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content FROM messages "
                "WHERE session = ? ORDER BY id DESC LIMIT ?",
                (session, max(1, limit)),
            ).fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    def clear_session(self, session: str) -> int:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM messages WHERE session = ?", (session,))
        return cursor.rowcount

    # --------------------------------------------------------------------- facts

    def set_fact(self, key: str, value: str) -> None:
        key = key.strip()
        value = value.strip()
        if not key or not value:
            raise ValueError("La clé et la valeur d'un souvenir ne peuvent pas être vides.")
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO facts(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = datetime('now')",
                (key, value),
            )

    def get_fact(self, key: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM facts WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def delete_fact(self, key: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM facts WHERE key = ?", (key,))
        return cursor.rowcount > 0

    def all_facts(self, limit: int = 50) -> list[dict[str, str]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT key, value FROM facts ORDER BY key LIMIT ?", (limit,)
            ).fetchall()
        return [{"key": row["key"], "value": row["value"]} for row in rows]

    def search_facts(self, query: str, limit: int = 10) -> list[dict[str, str]]:
        query = query.strip()
        if not query:
            return self.all_facts(limit)

        tokens = re.findall(r"\w+", query, flags=re.UNICODE)
        if self.has_fts and tokens:
            match = " AND ".join(f'"{token}"' for token in tokens)
            try:
                with self._connect() as conn:
                    rows = conn.execute(
                        "SELECT f.key, f.value FROM facts_fts "
                        "JOIN facts f ON f.id = facts_fts.rowid "
                        "WHERE facts_fts MATCH ? ORDER BY rank LIMIT ?",
                        (match, limit),
                    ).fetchall()
                if rows:
                    return [{"key": row["key"], "value": row["value"]} for row in rows]
            except sqlite3.OperationalError:
                pass

        pattern = f"%{query}%"
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT key, value FROM facts "
                "WHERE key LIKE ? OR value LIKE ? ORDER BY key LIMIT ?",
                (pattern, pattern, limit),
            ).fetchall()
        return [{"key": row["key"], "value": row["value"]} for row in rows]

    # --------------------------------------------------------------------- stats

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            messages = conn.execute("SELECT COUNT(*) AS n FROM messages").fetchone()["n"]
            facts = conn.execute("SELECT COUNT(*) AS n FROM facts").fetchone()["n"]
            sessions = conn.execute(
                "SELECT COUNT(DISTINCT session) AS n FROM messages"
            ).fetchone()["n"]
        return {
            "messages": messages,
            "facts": facts,
            "sessions": sessions,
            "path": str(self.path),
        }
