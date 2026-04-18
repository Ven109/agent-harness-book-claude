"""SQLite-backed Checkpointer — Chapter 21.

Three tables:

  - `sessions`:   identity + status + timestamps. No `user_message` or
                   `system_prompt` columns (editorial-audit fix). The first
                   user message and system prompt live inside
                   `checkpoints[version=1].transcript_json`; one row per
                   session is correct even though a session has many user
                   messages.
  - `checkpoints`: versioned transcript+plan+budget snapshots. New version
                    per turn; `INSERT` (not update) preserves history.
  - `tool_calls`:  side-effect log with idempotency keys.

Concurrency model: single-process only. The harness uses `sqlite3` sync with
an `asyncio.Lock` to serialize writes on the single shared connection. If
you want multi-process access, move to Postgres (LangGraph's
`AsyncPostgresSaver` is the reference) — the interface on this class is
deliberately shaped so the swap doesn't ripple into callers.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS checkpoints (
    session_id       TEXT NOT NULL,
    version          INTEGER NOT NULL,
    created_at       TEXT NOT NULL,
    transcript_json  TEXT NOT NULL,
    plan_json        TEXT,
    budget_spent_usd REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (session_id, version)
);

CREATE TABLE IF NOT EXISTS tool_calls (
    session_id      TEXT NOT NULL,
    call_id         TEXT NOT NULL,
    tool_name       TEXT NOT NULL,
    args_json       TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    status          TEXT NOT NULL,
    result_text     TEXT,
    started_at      TEXT NOT NULL,
    completed_at    TEXT,
    PRIMARY KEY (session_id, call_id)
);

CREATE INDEX IF NOT EXISTS idx_tool_calls_idempotency
    ON tool_calls(idempotency_key);
"""


@dataclass(frozen=True)
class PendingToolCall:
    """A tool call that was issued but never marked completed/failed.

    Returned by `check_pending_tool_calls` so resume logic can either
    verify the side effect externally or surface it for manual resolution.
    """

    session_id: str
    call_id: str
    tool_name: str
    args_json: str
    started_at: str


class Checkpointer:
    """Persistent session state. Single-process SQLite by default."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Sync transaction helper
    # ------------------------------------------------------------------

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Commit on clean exit; rollback on exception.

        Intentionally sync — the sqlite3 module is blocking. Async coords
        happen at a higher layer via `self._lock`. Do not `await` inside
        this block.
        """
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------

    async def start_session(
        self,
        session_id: str,
        user_message: str = "",
        system_prompt: str | None = None,
    ) -> None:
        """Record a new session (or refresh `updated_at` on an existing one).

        `user_message` and `system_prompt` are accepted for API compatibility
        with earlier sketches but intentionally ignored — they live in
        `checkpoints[version=1].transcript_json`. Keeping identity on
        `sessions` and content on `checkpoints` means a resume that adds a
        new user message doesn't overwrite history.
        """
        _ = user_message, system_prompt  # explicitly unused; see docstring
        async with self._lock:
            now = datetime.now(timezone.utc).isoformat()
            with self._transaction() as conn:
                # INSERT OR IGNORE preserves the original created_at when
                # re-starting an existing session.
                conn.execute(
                    "INSERT OR IGNORE INTO sessions "
                    "(session_id, created_at, updated_at, status) "
                    "VALUES (?, ?, ?, 'active')",
                    (session_id, now, now),
                )
                conn.execute(
                    "UPDATE sessions SET updated_at = ?, status = 'active' "
                    "WHERE session_id = ?",
                    (now, session_id),
                )

    async def set_session_status(self, session_id: str, status: str) -> None:
        """Mark a session's final status ('completed', 'failed', 'cancelled')."""
        async with self._lock:
            now = datetime.now(timezone.utc).isoformat()
            with self._transaction() as conn:
                conn.execute(
                    "UPDATE sessions SET status = ?, updated_at = ? "
                    "WHERE session_id = ?",
                    (status, now, session_id),
                )

    # ------------------------------------------------------------------
    # Checkpoints
    # ------------------------------------------------------------------

    async def save_checkpoint(
        self,
        session_id: str,
        transcript: list[dict],
        plan: dict | None,
        budget_spent_usd: float,
    ) -> int:
        """Persist a versioned snapshot. Returns the new version number."""
        async with self._lock:
            now = datetime.now(timezone.utc).isoformat()
            with self._transaction() as conn:
                row = conn.execute(
                    "SELECT COALESCE(MAX(version), 0) + 1 "
                    "FROM checkpoints WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                version = int(row[0])
                conn.execute(
                    "INSERT INTO checkpoints "
                    "(session_id, version, created_at, transcript_json, "
                    " plan_json, budget_spent_usd) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        session_id,
                        version,
                        now,
                        json.dumps(transcript),
                        json.dumps(plan) if plan is not None else None,
                        float(budget_spent_usd),
                    ),
                )
                conn.execute(
                    "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
                    (now, session_id),
                )
                return version

    async def load_latest(self, session_id: str) -> dict | None:
        """Return the most recent checkpoint, or None if there is none."""
        async with self._lock:
            row = self._conn.execute(
                "SELECT transcript_json, plan_json, budget_spent_usd, version "
                "FROM checkpoints WHERE session_id = ? "
                "ORDER BY version DESC LIMIT 1",
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "transcript": json.loads(row["transcript_json"]),
                "plan": (
                    json.loads(row["plan_json"])
                    if row["plan_json"] is not None
                    else None
                ),
                "budget_spent_usd": float(row["budget_spent_usd"]),
                "version": int(row["version"]),
            }

    # ------------------------------------------------------------------
    # Tool-call log
    # ------------------------------------------------------------------

    @staticmethod
    def compute_idempotency_key(
        session_id: str,
        tool_name: str,
        args: dict,
    ) -> str:
        """Canonical idempotency key: sha256 of session + name + sorted JSON args.

        Within a session, the same `(name, args)` is one operation. Across
        sessions, calls are deduped separately — two sessions writing to the
        same file legitimately can both run.
        """
        payload = (
            f"{session_id}:{tool_name}:{json.dumps(args, sort_keys=True, default=str)}"
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    async def record_tool_call_issued(
        self,
        session_id: str,
        call_id: str,
        tool_name: str,
        args: dict,
        idempotency_key: str,
    ) -> None:
        """Write-before-execute: record intent to run a side-effecting tool."""
        async with self._lock:
            now = datetime.now(timezone.utc).isoformat()
            with self._transaction() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO tool_calls "
                    "(session_id, call_id, tool_name, args_json, "
                    " idempotency_key, status, started_at) "
                    "VALUES (?, ?, ?, ?, ?, 'issued', ?)",
                    (
                        session_id,
                        call_id,
                        tool_name,
                        json.dumps(args, sort_keys=True, default=str),
                        idempotency_key,
                        now,
                    ),
                )

    async def record_tool_call_result(
        self,
        session_id: str,
        call_id: str,
        result_text: str,
        success: bool,
    ) -> None:
        """Close the loop: record the outcome."""
        async with self._lock:
            now = datetime.now(timezone.utc).isoformat()
            with self._transaction() as conn:
                conn.execute(
                    "UPDATE tool_calls "
                    "SET status = ?, result_text = ?, completed_at = ? "
                    "WHERE session_id = ? AND call_id = ?",
                    (
                        "completed" if success else "failed",
                        result_text,
                        now,
                        session_id,
                        call_id,
                    ),
                )

    async def find_completed_call(self, idempotency_key: str) -> dict | None:
        """Look up a prior completed call with the same idempotency key.

        If found, the caller returns the cached result instead of re-running
        the tool. This is the mechanism that prevents double-charging a
        payment on resume.
        """
        async with self._lock:
            row = self._conn.execute(
                "SELECT call_id, tool_name, args_json, result_text, status "
                "FROM tool_calls "
                "WHERE idempotency_key = ? AND status = 'completed' "
                "LIMIT 1",
                (idempotency_key,),
            ).fetchone()
            if row is None:
                return None
            return {
                "call_id": row["call_id"],
                "tool_name": row["tool_name"],
                "args_json": row["args_json"],
                "result_text": row["result_text"],
                "status": row["status"],
            }

    async def pending_tool_calls(
        self, session_id: str
    ) -> list[PendingToolCall]:
        """Tool calls issued but not completed. Used on resume."""
        async with self._lock:
            rows = self._conn.execute(
                "SELECT session_id, call_id, tool_name, args_json, started_at "
                "FROM tool_calls "
                "WHERE session_id = ? AND status = 'issued'",
                (session_id,),
            ).fetchall()
        return [
            PendingToolCall(
                session_id=row["session_id"],
                call_id=row["call_id"],
                tool_name=row["tool_name"],
                args_json=row["args_json"],
                started_at=row["started_at"],
            )
            for row in rows
        ]

    async def mark_tool_call_failed(
        self,
        session_id: str,
        call_id: str,
        reason: str,
    ) -> None:
        """Terminal: close a pending call as failed during resume cleanup."""
        await self.record_tool_call_result(
            session_id=session_id,
            call_id=call_id,
            result_text=f"marked failed on resume: {reason}",
            success=False,
        )

    # ------------------------------------------------------------------
    # Teardown
    # ------------------------------------------------------------------

    def close(self) -> None:
        """Close the underlying connection. Safe to call multiple times."""
        try:
            self._conn.close()
        except sqlite3.ProgrammingError:
            pass


# ---------------------------------------------------------------------------
# Serialization helpers — used by arun to shape checkpoint payloads.
# ---------------------------------------------------------------------------
#
# The helpers live in this module because they are paired with the
# `save_checkpoint` contract. They are deliberately tolerant of partial
# shapes so tests can exercise the checkpointer without constructing a full
# transcript. In production, `Transcript.to_dict()` / `Plan.to_dict()`
# provide the canonical shapes.


def _serialize_transcript(transcript: object) -> list[dict]:
    """Best-effort transcript serialization.

    Prefers the transcript's own `to_dict()` if present (the canonical
    Chapter 3 shape). Falls back to introspecting `.messages` and each
    message's `.to_dict()`.
    """
    if hasattr(transcript, "to_dict") and callable(transcript.to_dict):
        result = transcript.to_dict()
        if isinstance(result, list):
            return result
        if isinstance(result, dict) and "messages" in result:
            messages = result["messages"]
            if isinstance(messages, list):
                return messages
    messages = getattr(transcript, "messages", None)
    if messages is None:
        return []
    serialized: list[dict] = []
    for msg in messages:
        if hasattr(msg, "to_dict") and callable(msg.to_dict):
            serialized.append(msg.to_dict())
        else:
            serialized.append({"repr": repr(msg)})
    return serialized


def _serialize_plan(plan: object | None) -> dict | None:
    """Best-effort plan serialization. Returns None if `plan` is None."""
    if plan is None:
        return None
    if hasattr(plan, "to_dict") and callable(plan.to_dict):
        return plan.to_dict()
    return {"repr": repr(plan)}
