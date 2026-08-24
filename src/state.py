from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    fingerprint TEXT PRIMARY KEY,
    proposal_type TEXT NOT NULL,
    location_key TEXT,
    target_account_id TEXT,
    summary TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    operations_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    result_json TEXT NOT NULL DEFAULT '{}',
    error_text TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT,
    applied_at TEXT
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    website_count INTEGER NOT NULL,
    crm_count INTEGER NOT NULL,
    generated_count INTEGER NOT NULL
);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def fingerprint_for(proposal_type: str, location_key: str | None, operations: list[dict[str, Any]]) -> str:
    stable = {
        "proposal_type": proposal_type,
        "location_key": location_key,
        "operations": operations,
    }
    blob = json.dumps(stable, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


class StateStore:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connect() as con:
            con.executescript(SCHEMA)

    def connect(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con

    def add_proposal(
        self,
        proposal_type: str,
        location_key: str | None,
        target_account_id: str | None,
        summary: str,
        evidence: dict[str, Any],
        operations: list[dict[str, Any]],
    ) -> bool:
        fp = fingerprint_for(proposal_type, location_key, operations)
        with self.connect() as con:
            cur = con.execute(
                """
                INSERT OR IGNORE INTO proposals
                (fingerprint, proposal_type, location_key, target_account_id, summary,
                 evidence_json, operations_json, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    fp, proposal_type, location_key, target_account_id, summary,
                    json.dumps(evidence, sort_keys=True),
                    json.dumps(operations, sort_keys=True),
                    utcnow(),
                ),
            )
            return cur.rowcount == 1

    def list_proposals(self, status: str | None = None):
        sql = "SELECT * FROM proposals"
        args = []
        if status:
            sql += " WHERE status = ?"
            args.append(status)
        sql += " ORDER BY created_at, summary"
        with self.connect() as con:
            return [dict(r) for r in con.execute(sql, args).fetchall()]

    def get(self, fingerprint: str):
        with self.connect() as con:
            row = con.execute("SELECT * FROM proposals WHERE fingerprint=?", (fingerprint,)).fetchone()
            return dict(row) if row else None

    def reject(self, fingerprint: str):
        with self.connect() as con:
            con.execute(
                "UPDATE proposals SET status='rejected', decided_at=?, error_text=NULL WHERE fingerprint=?",
                (utcnow(), fingerprint),
            )

    def mark_applied(self, fingerprint: str, result: dict[str, Any]):
        with self.connect() as con:
            con.execute(
                """
                UPDATE proposals
                SET status='applied', decided_at=COALESCE(decided_at, ?), applied_at=?,
                    result_json=?, error_text=NULL
                WHERE fingerprint=?
                """,
                (utcnow(), utcnow(), json.dumps(result, sort_keys=True), fingerprint),
            )

    def save_progress(self, fingerprint: str, result: dict[str, Any]):
        with self.connect() as con:
            con.execute(
                "UPDATE proposals SET result_json=?, error_text=NULL WHERE fingerprint=?",
                (json.dumps(result, sort_keys=True), fingerprint),
            )

    def save_error(self, fingerprint: str, error: str):
        with self.connect() as con:
            con.execute(
                "UPDATE proposals SET error_text=? WHERE fingerprint=?",
                (error[:4000], fingerprint),
            )

    def record_run(self, website_count: int, crm_count: int, generated_count: int):
        with self.connect() as con:
            con.execute(
                "INSERT INTO runs(started_at, website_count, crm_count, generated_count) VALUES(?,?,?,?)",
                (utcnow(), website_count, crm_count, generated_count),
            )
