"""Typed transcript, messages, and content blocks — built in Chapter 3.

The transcript is the state of the agent loop: a sequence of typed Messages,
each holding one or more typed content Blocks. The shape is adapter-neutral;
per-provider translation lives in the `providers/` package.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4


Role = Literal["user", "assistant", "system"]


@dataclass(frozen=True)
class TextBlock:
    text: str
    kind: Literal["text"] = "text"


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict
    kind: Literal["tool_call"] = "tool_call"


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    content: str
    is_error: bool = False
    kind: Literal["tool_result"] = "tool_result"


@dataclass(frozen=True)
class ReasoningBlock:
    """Model-internal reasoning ("thinking" on Anthropic, "reasoning" on OpenAI).

    Emitted by reasoning-enabled providers before the final answer or tool
    call. The `text` is the reasoning trace; `metadata` holds vendor-specific
    fields (e.g., Anthropic's `signature`, or an OpenAI `reasoning_item_id`)
    that the adapter needs to round-trip when preserving reasoning across
    turns.
    """

    text: str
    metadata: dict = field(default_factory=dict)
    kind: Literal["reasoning"] = "reasoning"


Block = TextBlock | ToolCall | ToolResult | ReasoningBlock


@dataclass
class Message:
    role: Role
    blocks: list[Block]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: str = field(default_factory=lambda: str(uuid4()))

    @classmethod
    def user_text(cls, text: str) -> "Message":
        return cls(role="user", blocks=[TextBlock(text)])

    @classmethod
    def assistant_text(cls, text: str, *, reasoning: "ReasoningBlock | None" = None) -> "Message":
        blocks: list[Block] = []
        if reasoning is not None:
            blocks.append(reasoning)
        blocks.append(TextBlock(text))
        return cls(role="assistant", blocks=blocks)

    @classmethod
    def assistant_tool_call(
        cls, call: ToolCall, *, reasoning: "ReasoningBlock | None" = None
    ) -> "Message":
        blocks: list[Block] = []
        if reasoning is not None:
            blocks.append(reasoning)
        blocks.append(call)
        return cls(role="assistant", blocks=blocks)

    @classmethod
    def tool_result(cls, result: ToolResult) -> "Message":
        # Conventionally attached to the "user" role; adapters remap for
        # providers (OpenAI) that use a separate "tool" role.
        return cls(role="user", blocks=[result])

    @classmethod
    def from_assistant_response(cls, response: "Any") -> "Message":
        """Build an assistant `Message` from a `ProviderResponse`.

        Reasoning (if emitted) goes in first as a `ReasoningBlock`. One
        `ToolCall` block is emitted per entry in `response.tool_calls` —
        preserving batched (parallel) tool invocations as separate blocks
        in a single assistant message, after any text the model wrote
        first. If there are no tool calls, the answer is one `TextBlock`. Vendor-specific
        metadata — Anthropic signature, OpenAI encrypted reasoning items —
        is merged into `ReasoningBlock.metadata` for round-trip.
        """
        reasoning: ReasoningBlock | None = None
        has_reasoning = (
            bool(response.reasoning_text)
            or bool(getattr(response, "reasoning_metadata", None))
        )
        if has_reasoning:
            meta: dict = {"provider_tokens": response.reasoning_tokens}
            meta.update(getattr(response, "reasoning_metadata", None) or {})
            reasoning = ReasoningBlock(
                text=response.reasoning_text or "",
                metadata=meta,
            )

        blocks: list[Block] = []
        if reasoning is not None:
            blocks.append(reasoning)

        tool_calls = getattr(response, "tool_calls", ())
        if tool_calls:
            if response.text:
                blocks.append(TextBlock(text=response.text))
            for ref in tool_calls:
                blocks.append(ToolCall(
                    id=getattr(ref, "id", "") or "",
                    name=getattr(ref, "name", "") or "",
                    args=dict(getattr(ref, "args", {}) or {}),
                ))
        else:
            blocks.append(TextBlock(text=response.text or ""))

        return cls(role="assistant", blocks=blocks)

    # ------------------------------------------------------------------
    # Serialization helpers — used by Ch 21 checkpointing.
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "role": self.role,
            "created_at": self.created_at.isoformat(),
            "blocks": [_block_to_dict(b) for b in self.blocks],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Message":
        created_at_raw = data.get("created_at")
        if isinstance(created_at_raw, str):
            created_at = datetime.fromisoformat(created_at_raw)
        else:
            created_at = datetime.now(timezone.utc)
        blocks = [_block_from_dict(b) for b in data.get("blocks", [])]
        return cls(
            role=data["role"],
            blocks=blocks,
            created_at=created_at,
            id=data.get("id") or str(uuid4()),
        )


@dataclass
class Transcript:
    messages: list[Message] = field(default_factory=list)
    system: str | None = None

    def append(self, message: Message) -> None:
        self.messages.append(message)

    def extend(self, messages: list[Message]) -> None:
        self.messages.extend(messages)

    def last(self) -> Message | None:
        return self.messages[-1] if self.messages else None

    def __len__(self) -> int:
        return len(self.messages)

    # ------------------------------------------------------------------
    # Serialization — Ch 21 checkpointing writes these to disk.
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "system": self.system,
            "messages": [m.to_dict() for m in self.messages],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Transcript":
        messages = [Message.from_dict(m) for m in data.get("messages", [])]
        return cls(messages=messages, system=data.get("system"))


# ----------------------------------------------------------------------
# Block (de)serialization
# ----------------------------------------------------------------------


def _block_to_dict(block: Block) -> dict[str, Any]:
    # `asdict` on a frozen dataclass returns a shallow copy we can mutate.
    return asdict(block)


def _block_from_dict(data: dict[str, Any]) -> Block:
    kind = data.get("kind")
    match kind:
        case "text":
            return TextBlock(text=data["text"])
        case "tool_call":
            return ToolCall(
                id=data["id"],
                name=data["name"],
                args=dict(data.get("args") or {}),
            )
        case "tool_result":
            return ToolResult(
                call_id=data["call_id"],
                content=data["content"],
                is_error=bool(data.get("is_error", False)),
            )
        case "reasoning":
            return ReasoningBlock(
                text=data["text"],
                metadata=dict(data.get("metadata") or {}),
            )
        case _:
            raise ValueError(f"unknown block kind: {kind!r}")
