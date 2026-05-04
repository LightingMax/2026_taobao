from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


@dataclass
class AttemptRecord:
    run_id: str
    order_id: str
    action: str
    status: str
    detail: str
    evidence_file: str


class Ledger:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.conn = sqlite3.connect(str(db_path))
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA synchronous=NORMAL;")
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
              run_id TEXT PRIMARY KEY,
              started_at TEXT NOT NULL,
              finished_at TEXT,
              status TEXT NOT NULL,
              scanned_count INTEGER NOT NULL DEFAULT 0,
              click_success_count INTEGER NOT NULL DEFAULT 0,
              errors_count INTEGER NOT NULL DEFAULT 0,
              note TEXT
            );

            CREATE TABLE IF NOT EXISTS attempts (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_id TEXT NOT NULL,
              order_id TEXT NOT NULL,
              action TEXT NOT NULL,
              status TEXT NOT NULL,
              detail TEXT,
              evidence_file TEXT,
              created_at TEXT NOT NULL,
              FOREIGN KEY(run_id) REFERENCES runs(run_id)
            );
            """
        )
        self.conn.commit()

    def create_run(self, run_id: str) -> None:
        now = _now_iso()
        self.conn.execute(
            "INSERT INTO runs(run_id, started_at, status) VALUES (?, ?, ?)",
            (run_id, now, "running"),
        )
        self.conn.commit()

    def finish_run(
        self,
        run_id: str,
        status: str,
        scanned_count: int,
        click_success_count: int,
        errors_count: int,
        note: Optional[str] = None,
    ) -> None:
        now = _now_iso()
        self.conn.execute(
            """
            UPDATE runs
            SET finished_at = ?, status = ?, scanned_count = ?, click_success_count = ?, errors_count = ?, note = ?
            WHERE run_id = ?
            """,
            (now, status, scanned_count, click_success_count, errors_count, note, run_id),
        )
        self.conn.commit()

    def add_attempt(self, rec: AttemptRecord) -> None:
        self.conn.execute(
            """
            INSERT INTO attempts(run_id, order_id, action, status, detail, evidence_file, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.run_id,
                rec.order_id,
                rec.action,
                rec.status,
                rec.detail,
                rec.evidence_file,
                _now_iso(),
            ),
        )
        self.conn.commit()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
