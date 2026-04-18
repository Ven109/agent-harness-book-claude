"""Tool dataclass and SideEffect literal — built in Chapter 4.

Extended in Appendix F.2 with an optional async `arun` callable so
tools that are naturally async (MCP, sub-agent spawning, lease
acquisition) don't have to bridge through `asyncio.run(...)` inside a
sync dispatcher. Exactly one of `run` / `arun` must be set.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Awaitable, Callable, Literal


SideEffect = Literal["read", "write", "network", "mutate", "filesystem"]


@dataclass(frozen=True)
class Tool:
    """A callable exposed to the model.

    name        -- stable identifier the model calls by.
    description -- contract text the model reads. Must state scope,
                   preconditions, and side effects in plain English.
    input_schema -- JSON Schema for the arguments dict.
    run         -- sync callable. Accepts kwargs matching the schema;
                   returns a string (what the model will see as the
                   result). Exactly one of run/arun must be set.
    arun        -- async callable. Same contract as `run`, but returns
                   an awaitable. Used by naturally-async tools.
    side_effects -- declared effect tags. Used by the permission layer.
    """

    name: str
    description: str
    input_schema: dict
    run: Callable[..., str] | None = None
    arun: Callable[..., Awaitable[str]] | None = None
    side_effects: frozenset[SideEffect] = field(default_factory=frozenset)

    def schema_for_provider(self) -> dict:
        """The dict shape providers expect (Anthropic-flavored)."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }

    def __post_init__(self) -> None:
        if self.run is None and self.arun is None:
            raise ValueError(
                f"tool {self.name!r}: exactly one of run/arun required"
            )
        if self.run is not None and self.arun is not None:
            raise ValueError(
                f"tool {self.name!r}: only one of run/arun may be set"
            )
