"""Banco de dados SQLite: histórico de traduções e configurações."""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import List, Dict, Optional


class Database:
    def __init__(self, path: str | None = None):
        if path is None:
            base = os.path.expanduser("~/.gst")
            os.makedirs(base, exist_ok=True)
            path = os.path.join(base, "gst.db")
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    source_text TEXT,
                    translated_text TEXT,
                    source_lang TEXT,
                    target_lang TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS kv (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            cur.execute("CREATE INDEX IF NOT EXISTS idx_history_ts ON history(ts)")
            self._conn.commit()

    def add_history(self, source_text: str, translated_text: str,
                    source_lang: str = "", target_lang: str = "pt") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO history (ts, source_text, translated_text, source_lang, target_lang) VALUES (?,?,?,?,?)",
                (time.time(), source_text, translated_text, source_lang, target_lang),
            )
            self._conn.commit()

    def recent_history(self, limit: int = 100) -> List[Dict]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM history ORDER BY ts DESC LIMIT ?", (limit,))
            rows = cur.fetchall()
        return [dict(r) for r in rows]

    def search_history(self, query: str, limit: int = 100) -> List[Dict]:
        with self._lock:
            like = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            cur = self._conn.execute(
                "SELECT * FROM history WHERE source_text LIKE ? ESCAPE '\\' OR translated_text LIKE ? ESCAPE '\\' ORDER BY ts DESC LIMIT ?",
                (like, like, limit),
            )
            rows = cur.fetchall()
        return [dict(r) for r in rows]

    def clear_history(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM history")
            self._conn.commit()

    def set_kv(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO kv (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
            self._conn.commit()

    def get_kv(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self._lock:
            cur = self._conn.execute("SELECT value FROM kv WHERE key=?", (key,))
            row = cur.fetchone()
        return row["value"] if row else default

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass
