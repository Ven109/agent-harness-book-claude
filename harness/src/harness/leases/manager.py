"""LeaseManager — exclusive-write leases for parallel sub-agents (Chapter 17).

Plus the leased file tools (Appendix F.2): because these acquire / check the
lease manager, they must be async tools. The earlier-draft versions used
`asyncio.get_event_loop().run_until_complete(...)` inside a sync tool, which
raises `RuntimeError: This event loop is already running` when dispatched
from `ToolRegistry.adispatch`. `@async_tool` + `await` is the correct path.

In-process only: the backing store is a dict guarded by an `asyncio.Lock`.
For distributed leases, swap the store for Postgres advisory locks or Redis
SETNX without touching the interface.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from ..tools.base import Tool
from ..tools.decorator import async_tool


@dataclass
class Lease:
    """An exclusive lease on a named resource.

    The `token` is required for any subsequent operation on the resource —
    a stale holder that forgot to release gets rejected by its next write.
    """

    resource: str
    holder: str
    token: str
    expires_at: datetime


class LeaseConflict(Exception):
    """Raised when a lease cannot be acquired or verified."""


@dataclass
class LeaseManager:
    """Mediates exclusive access to named resources across concurrent agents.

    Async-safe: every public method takes an `asyncio.Lock` around the
    internal store. Multiple coroutines in the same event loop can call
    `acquire` concurrently and they will serialize correctly.
    """

    _leases: dict[str, Lease] = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    # snippet: lease_acquire
    async def acquire(
        self,
        resource: str,
        holder: str,
        ttl: timedelta = timedelta(seconds=60),
    ) -> Lease:
        """Acquire a lease on `resource`. Raises `LeaseConflict` if held."""
        async with self._lock:
            existing = self._leases.get(resource)
            now = datetime.now(timezone.utc)
            if existing is not None:
                if existing.expires_at > now:
                    raise LeaseConflict(
                        f"resource {resource!r} held by {existing.holder!r}"
                    )
                # Expired — reap and continue.
                del self._leases[resource]
            lease = Lease(
                resource=resource,
                holder=holder,
                token=str(uuid4()),
                expires_at=now + ttl,
            )
            self._leases[resource] = lease
            return lease
    # endsnippet

    async def release(self, lease: Lease) -> None:
        """Release `lease`. Silent no-op if the token doesn't match (the
        lease was already expired and re-acquired by someone else)."""
        async with self._lock:
            existing = self._leases.get(lease.resource)
            if existing is not None and existing.token == lease.token:
                del self._leases[lease.resource]

    async def renew(
        self,
        lease: Lease,
        ttl: timedelta = timedelta(seconds=60),
    ) -> Lease:
        """Extend the lease. Raises `LeaseConflict` if the lease is no
        longer valid (expired or already taken by someone else)."""
        async with self._lock:
            existing = self._leases.get(lease.resource)
            if existing is None or existing.token != lease.token:
                raise LeaseConflict("lease no longer valid")
            renewed = Lease(
                resource=lease.resource,
                holder=lease.holder,
                token=lease.token,
                expires_at=datetime.now(timezone.utc) + ttl,
            )
            self._leases[lease.resource] = renewed
            return renewed

    async def check(self, resource: str, token: str) -> bool:
        """True iff the token is currently valid for the resource."""
        async with self._lock:
            existing = self._leases.get(resource)
            return (
                existing is not None
                and existing.token == token
                and existing.expires_at > datetime.now(timezone.utc)
            )


# ---------------------------------------------------------------------------
# Leased file tools — Appendix F.2
# ---------------------------------------------------------------------------


def acquire_file_lease(mgr: LeaseManager, holder: str) -> Tool:
    """Tool factory: acquire an exclusive write-lease on a file."""

    @async_tool(side_effects={"write"})
    async def acquire_file_lease(path: str, ttl_seconds: int = 60) -> str:
        """Acquire an exclusive write-lease on a file.

        path: the file you intend to modify.
        ttl_seconds: how long to hold the lease before auto-expiry.

        Returns a lease token to include in subsequent edit calls.
        If another agent holds a lease on the same file, returns an
        error; wait and retry, or choose a different approach.
        """
        try:
            lease = await mgr.acquire(
                path, holder, ttl=timedelta(seconds=ttl_seconds)
            )
        except LeaseConflict as e:
            return f"could not acquire lease: {e}"
        return f"token={lease.token} (expires in {ttl_seconds}s)"

    return acquire_file_lease


def edit_lines_leased(mgr: LeaseManager) -> Tool:
    """Tool factory: edit a line range only after the lease token checks out."""

    @async_tool(side_effects={"write"})
    async def edit_lines_leased(
        path: str,
        start_line: int,
        end_line: int,
        replacement: str,
        lease_token: str,
    ) -> str:
        """Replace a line range, verifying a lease token for the file.

        path: the file to edit.
        start_line: 1-based inclusive start.
        end_line: 1-based inclusive end.
        replacement: the text that replaces lines [start_line, end_line].
        lease_token: obtained from acquire_file_lease. Required.
        """
        ok = await mgr.check(path, lease_token)
        if not ok:
            return f"edit rejected: lease for {path} is invalid or expired"

        # Perform the edit directly here rather than delegating into a sync
        # `edit_lines.run(...)`. We read, splice, and write on a worker thread
        # so the event loop stays responsive on large files.
        def _do_edit() -> str:
            from pathlib import Path

            p = Path(path)
            if not p.exists():
                return f"edit rejected: {path} does not exist"
            if start_line < 1 or end_line < start_line:
                return (
                    f"edit rejected: invalid line range "
                    f"[{start_line}, {end_line}]"
                )
            original_lines = p.read_text().splitlines(keepends=True)
            if end_line > len(original_lines):
                return (
                    f"edit rejected: end_line {end_line} exceeds file length "
                    f"({len(original_lines)} lines)"
                )
            # Normalize the replacement to end with a newline to match file convention.
            replacement_text = replacement
            if replacement_text and not replacement_text.endswith("\n"):
                replacement_text += "\n"
            new_lines = (
                original_lines[: start_line - 1]
                + [replacement_text]
                + original_lines[end_line:]
            )
            p.write_text("".join(new_lines))
            return (
                f"edited {path} lines {start_line}-{end_line} "
                f"({end_line - start_line + 1} lines replaced)"
            )

        return await asyncio.to_thread(_do_edit)

    return edit_lines_leased


def leased_file_tools(mgr: LeaseManager, holder: str) -> list[Tool]:
    """Convenience bundle of the two leased file tools."""
    return [acquire_file_lease(mgr, holder), edit_lines_leased(mgr)]
