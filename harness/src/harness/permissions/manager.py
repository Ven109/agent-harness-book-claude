"""Permission manager, request/outcome types, and built-in policies (Chapter 14).

A `PermissionManager` is a small pipeline the registry calls before every
tool dispatch. It holds a policy (a callable that returns an `allow` /
`deny` / `ask` outcome), delegates `ask` decisions to a human prompt, and
caches session-wide approvals with bounded LRU-TTL semantics so a previously
approved exact-argument call doesn't re-prompt.

Built-in policies (all composable via `compose()`):

- `always_allow` — equivalent to no permission layer. Useful in tests and
  in isolated eval sandboxes.
- `by_side_effect` — gates decisions on `read` / `write` / `network` /
  `mutate` tags declared on the tool.
- `path_allowlist` — for any tool tagged with the `filesystem` side effect
  (or constructed with `filesystem=True` in a call record), canonicalize
  the `path` argument and verify it lives under an allowed root. This keys
  on the **side-effect tag**, not hardcoded tool names — so MCP filesystem
  tools (tagged via `per_tool_overrides` at wrap time) are gated alongside
  built-in `read_file_viewport` / `edit_lines`.
"""

from __future__ import annotations

import inspect
import json
import re
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, Literal

from ..tools.base import Tool


Decision = Literal["allow", "deny", "ask"]


@dataclass(frozen=True)
class PermissionRequest:
    tool_name: str
    args: dict
    side_effects: frozenset[str]


@dataclass(frozen=True)
class PermissionOutcome:
    decision: Decision
    reason: str = ""
    remember_for_session: bool = True


Policy = Callable[[PermissionRequest], PermissionOutcome]
HumanPrompt = Callable[[PermissionRequest], Awaitable[Decision]]


# ---------------------------------------------------------------------------
# Policies
# ---------------------------------------------------------------------------

_PRECEDENCE: dict[Decision, int] = {"deny": 0, "ask": 1, "allow": 2}


def always_allow() -> Policy:
    """Policy that allows every call. Safe only in isolated eval sandboxes."""

    def _check(_req: PermissionRequest) -> PermissionOutcome:
        return PermissionOutcome("allow", "always_allow policy")

    return _check


def always_deny() -> Policy:
    def _check(_req: PermissionRequest) -> PermissionOutcome:
        return PermissionOutcome("deny", "always_deny policy")

    return _check


# snippet: by_side_effect
def by_side_effect(
    read: Decision = "allow",
    write: Decision = "ask",
    network: Decision = "ask",
    mutate: Decision = "ask",
    filesystem: Decision = "allow",
) -> Policy:
    """Decide based on declared side effects. Most-restrictive wins.

    `filesystem` is advisory — path gating lives in `path_allowlist`. We
    keep it at `allow` by default so composing `path_allowlist` then
    `by_side_effect` gives the expected behaviour (path check runs first;
    side-effect severity applies afterwards).
    """

    table: dict[str, Decision] = {
        "read": read,
        "write": write,
        "network": network,
        "mutate": mutate,
        "filesystem": filesystem,
    }

    def _check(req: PermissionRequest) -> PermissionOutcome:
        decisions: list[tuple[Decision, str]] = [
            (table[tag], tag)
            for tag in req.side_effects
            if tag in table
        ]
        if not decisions:
            return PermissionOutcome("allow", "no gated side effects declared")
        d, src = min(decisions, key=lambda dp: _PRECEDENCE[dp[0]])
        return PermissionOutcome(d, f"side-effect {src!r} -> {d}")

    return _check
# endsnippet


def path_allowlist(allowed_dirs: list[str | Path]) -> Policy:
    """Gate any *filesystem* tool by canonicalized-path allowlist.

    A tool is considered a filesystem tool when its `side_effects` include
    the `"filesystem"` tag, regardless of name. MCP filesystem servers
    should be tagged explicitly at wrap time so they're caught here.

    The policy canonicalizes the `path` argument with `Path.resolve()` and
    requires it to live under one of `allowed_dirs`. Tools without a path
    argument are passed through (other policies will gate them).
    """

    if not allowed_dirs:
        raise ValueError("path_allowlist requires at least one allowed directory")
    allowed = [Path(d).expanduser().resolve() for d in allowed_dirs]

    def _check(req: PermissionRequest) -> PermissionOutcome:
        if "filesystem" not in req.side_effects:
            return PermissionOutcome("allow", "not a filesystem tool")
        path_arg = req.args.get("path")
        if path_arg is None:
            return PermissionOutcome(
                "allow", "filesystem tool without a path argument"
            )
        if not isinstance(path_arg, (str, Path)):
            return PermissionOutcome(
                "deny", f"path argument must be a string, got {type(path_arg).__name__}"
            )
        try:
            target = Path(path_arg).expanduser().resolve()
        except OSError as e:
            return PermissionOutcome("deny", f"bad path {path_arg!r}: {e}")
        for root in allowed:
            try:
                target.relative_to(root)
                return PermissionOutcome("allow", f"path under {root}")
            except ValueError:
                continue
        return PermissionOutcome(
            "deny", f"path {target} not under any allowed root: {allowed}"
        )

    return _check


# snippet: named_by_user
def named_by_user(user_message: str, argument: str) -> Policy:
    """Ask before a call whose target the user never mentioned.

    Text the agent read may influence what it writes. Who receives it has to
    come from the user. `argument` is the parameter that holds the target.
    """

    named = set(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", user_message.lower()))

    def _check(req: PermissionRequest) -> PermissionOutcome:
        if argument not in req.args:
            return PermissionOutcome("allow", f"no {argument!r} argument")
        target = str(req.args[argument]).strip().lower()
        if target in named:
            return PermissionOutcome("allow", f"the user named {target}")
        return PermissionOutcome("ask", f"the user never mentioned {target}")

    return _check
# endsnippet


def compose(*policies: Policy) -> Policy:
    """Compose policies left-to-right; first non-`allow` decision wins."""

    def _check(req: PermissionRequest) -> PermissionOutcome:
        for p in policies:
            outcome = p(req)
            if outcome.decision != "allow":
                return outcome
        return PermissionOutcome("allow", "all policies allowed")

    return _check


# ---------------------------------------------------------------------------
# Human prompt
# ---------------------------------------------------------------------------

async def default_cli_prompt(req: PermissionRequest) -> Decision:
    """Trivial stdin prompt. Replace with a richer UI in production."""
    print("\nPermission request:")
    print(f"  tool: {req.tool_name}")
    print(f"  args: {req.args}")
    print(f"  side effects: {sorted(req.side_effects)}")
    response = input("Allow? [y/N]: ").strip().lower()
    return "allow" if response == "y" else "deny"


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------

@dataclass
class PermissionPolicy:
    """Bundle of policy + defaults. Used for cohesive configuration passing.

    The manager accepts either a `PermissionPolicy` or a plain `Policy`
    callable; this dataclass exists so callers can name + compose their
    rules in one place.
    """

    policy: Policy
    name: str = "custom"


@dataclass
class PermissionManager:
    """Gate tool dispatch on a policy with session-cached approvals.

    Approvals are cached as exact `(tool_name, args)` keys with a bounded
    LRU and a TTL — old approvals expire so a long-running session can't
    accumulate unbounded approved-call state. A call that wasn't approved
    (or whose approval expired / was evicted) prompts again.
    """

    policy: Policy | PermissionPolicy
    human_prompt: HumanPrompt = field(default=default_cli_prompt)
    cache_max_entries: int = 512
    cache_ttl_seconds: float = 3600.0
    _cache: "OrderedDict[str, float]" = field(default_factory=OrderedDict)

    def _resolved_policy(self) -> Policy:
        if isinstance(self.policy, PermissionPolicy):
            return self.policy.policy
        return self.policy

    def _now(self) -> float:
        return time.monotonic()

    def _cache_key(self, tool_name: str, args: dict) -> str:
        return f"{tool_name}:{json.dumps(args, sort_keys=True, default=str)}"

    def _prune(self) -> None:
        now = self._now()
        # evict expired entries
        expired = [
            k for k, ts in self._cache.items()
            if now - ts > self.cache_ttl_seconds
        ]
        for k in expired:
            self._cache.pop(k, None)
        # enforce bounded size (LRU — oldest inserted/updated first)
        while len(self._cache) > self.cache_max_entries:
            self._cache.popitem(last=False)

    def _remember(self, key: str) -> None:
        self._cache[key] = self._now()
        self._cache.move_to_end(key, last=True)
        self._prune()

    def _is_cached(self, key: str) -> bool:
        ts = self._cache.get(key)
        if ts is None:
            return False
        if self._now() - ts > self.cache_ttl_seconds:
            self._cache.pop(key, None)
            return False
        self._cache.move_to_end(key, last=True)
        return True

    async def check(self, tool: Tool, args: dict) -> PermissionOutcome:
        """Consult policy + cache; prompt the human on `ask` decisions."""
        key = self._cache_key(tool.name, args)
        if self._is_cached(key):
            return PermissionOutcome(
                "allow", "previously approved this session",
                remember_for_session=True,
            )

        req = PermissionRequest(
            tool_name=tool.name,
            args=args,
            side_effects=tool.side_effects,
        )
        outcome = self._resolved_policy()(req)

        if outcome.decision == "ask":
            decision = await self._invoke_prompt(req)
            outcome = PermissionOutcome(
                decision=decision,
                reason=f"human said {decision}",
                remember_for_session=(decision == "allow"),
            )

        if outcome.decision == "allow" and outcome.remember_for_session:
            self._remember(key)
        return outcome

    async def _invoke_prompt(self, req: PermissionRequest) -> Decision:
        """Accept either sync or async human-prompt callables."""
        result = self.human_prompt(req)
        if inspect.isawaitable(result):
            return await result
        return result  # type: ignore[return-value]
