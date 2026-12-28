"""Shared by all chapter scripts: the broken shop, its tools, a stand-in model.

The stand-in model replays the decisions we wrote for it, so every script runs
without an API key and prints the same output everywhere. Tools, tests, files
and guards are real. Chapters 2, 5, 9, 14 and the finished agent also accept
`--live`, which uses Claude Sonnet 5.6 and your API key.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from types import SimpleNamespace

import tiktoken

from harness.messages import TextBlock, ToolCall, ToolResult, Transcript
from harness.providers.base import Provider, ProviderResponse, StreamEvent, ToolCallRef, accumulate
from harness.providers.mock import MockProvider
from harness.tools.base import Tool
from harness.tools.decorator import tool

LIVE = "--live" in sys.argv
HERE = Path(__file__).parent


def _no_tables(_name: str):
    raise OSError("the book counts four characters as one token")


if not LIVE:
    import logging

    logging.getLogger("harness.context.accountant").setLevel(logging.ERROR)
    tiktoken.get_encoding = _no_tables


# --- the project the agent works on ---------------------------------------

def new_shop() -> Path:
    """A fresh copy of the shop with its bug, in a temporary folder."""
    folder = Path(tempfile.mkdtemp(prefix="shop-"))
    shutil.copytree(HERE / "shop", folder, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__"))
    return folder


def run_tests_in(shop: Path) -> str:
    done = subprocess.run(
        [sys.executable, "-B", "-m", "unittest"], cwd=shop,
        capture_output=True, text=True, timeout=60,
    )
    failed = re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)
    reasons = re.findall(r"^(\w*Error: .*)$", done.stderr, re.M)
    if done.returncode == 0:
        return "all tests pass"
    return "\n".join([f"{len(failed)} failed", *map(" ".join, zip(failed, reasons))])


def tests_pass(shop: Path) -> bool:
    return run_tests_in(shop) == "all tests pass"


def shop_tools(shop: Path) -> list[Tool]:
    def inside(path: str) -> Path:
        full = (shop / path).resolve()
        if not full.is_relative_to(shop.resolve()):
            raise ValueError(f"{path} is outside the project")
        if not full.is_file():
            files = sorted(p.name for p in shop.glob("*.*"))
            raise ValueError(f"no file {path}. The project has: {', '.join(files)}")
        return full

    @tool(side_effects={"read"})
    def read_file(path: str) -> str:
        """Read a file of the project.

        path: relative to the project folder.
        """
        return inside(path).read_text(encoding="utf-8")

    @tool(side_effects={"write"})
    def edit_file(path: str, old: str, new: str) -> str:
        """Replace one exact piece of text in a file.

        old: must occur exactly once in the file.
        """
        file = inside(path)
        text = file.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise ValueError(f"`old` occurs {text.count(old)} times in {path}, expected 1")
        file.write_text(text.replace(old, new), encoding="utf-8")
        return f"edited {path}"

    @tool(side_effects={"read"})
    def run_tests() -> str:
        """Run the project's tests."""
        return run_tests_in(shop)

    return [read_file, edit_file, run_tests]


FIX = {"path": "cart.py", "old": "sum(prices) - discount_percent",
       "new": "sum(prices) * (1 - discount_percent / 100)"}


# --- the stand-in model ----------------------------------------------------

class Seen:
    """What a model sees on one turn, in a form that is easy to script."""

    def __init__(self, transcript: Transcript, tools: list[dict]) -> None:
        self.system = transcript.system or ""
        self.tools = [t["name"] for t in tools]
        self.calls: list[str] = []
        self.results: list[str] = []
        self.user: list[str] = []
        for block in (b for m in transcript.messages for b in m.blocks):
            if isinstance(block, ToolCall):
                self.calls.append(block.name)
            elif isinstance(block, ToolResult):
                self.results.append(block.content)
            elif isinstance(block, TextBlock):
                self.user.append(block.text)

    @property
    def last(self) -> str:
        return self.results[-1] if self.results else ""


Brain = Callable[[Seen], ProviderResponse]


def say(text: str, thinking: int = 0) -> ProviderResponse:
    return ProviderResponse(text=text, output_tokens=thinking)


def use(tool_name: str, /, thinking: int = 0, **args) -> ProviderResponse:
    return use_all((tool_name, args), thinking=thinking)


def use_all(*calls: tuple[str, dict], thinking: int = 0) -> ProviderResponse:
    refs = tuple(ToolCallRef("", name, args) for name, args in calls)
    return ProviderResponse(tool_calls=refs, stop_reason="tool_use", output_tokens=thinking)


class StandIn(Provider):
    """Scripted decisions, realistic bill.

    It counts tokens (four characters each) and remembers which prompt
    beginnings it has seen, the way a provider's prompt cache does.
    """

    max_output_tokens = 4_000

    def __init__(self, brain: Brain, model: str = "claude-sonnet-5-6", cache: bool = True) -> None:
        self.brain, self.model, self.name = brain, model, "anthropic"
        self.cache = cache
        self._cached: set[str] = set()
        self._calls = 0

    async def astream(
        self, transcript: Transcript, tools: list[dict]
    ) -> AsyncIterator[StreamEvent]:
        parts = [json.dumps(tools), transcript.system or ""]
        parts += [json.dumps(m.to_dict()["blocks"]) for m in transcript.messages]
        total = read = 0
        digest = hashlib.sha256()
        for part in parts:
            digest.update(part.encode() + b"\0")
            total += (len(part) + 3) // 4
            if digest.hexdigest() in self._cached:
                read = total
            self._cached.add(digest.hexdigest())
        decision = self.brain(Seen(transcript, tools))
        calls = []
        for ref in decision.tool_calls:
            self._calls += 1
            calls.append(ToolCallRef(f"call-{self._calls}", ref.name, ref.args))
        visible = (decision.text or "") + "".join(json.dumps(c.args) + c.name for c in calls)
        reply = ProviderResponse(
            text=decision.text, tool_calls=tuple(calls), stop_reason=decision.stop_reason,
            input_tokens=total, cache_read_tokens=read if self.cache else 0,
            cache_write_tokens=total - read if self.cache else 0,
            output_tokens=decision.output_tokens + (len(visible) + 3) // 4,
        )
        async for event in MockProvider([reply]).astream(transcript, tools):
            yield event

    async def acomplete(self, transcript: Transcript, tools: list[dict]) -> ProviderResponse:
        return await accumulate(self.astream(transcript, tools))


def model(brain: Brain, name: str = "claude-sonnet-5-6") -> Provider:
    if LIVE:
        from harness.providers.anthropic import AnthropicProvider

        return AnthropicProvider(model=name)
    return StandIn(brain, name)


def fix_the_bug(seen: Seen) -> ProviderResponse:
    """The decisions of a competent model on the shop's bug."""
    if "all tests pass" in seen.last:
        return say("Fixed: the discount was subtracted as an amount, not as a percentage.")
    step = len(seen.calls)
    if step == 0:
        return use("run_tests", thinking=60)
    if step == 1:
        return use("read_file", thinking=40, path="cart.py")
    if step == 2:
        return use("edit_file", thinking=150, **FIX)
    return use("run_tests", thinking=20)


# --- the raw API, for Chapter 2 ---------------------------------------------

def scripted_client(*replies: list[dict]):
    """Stands in for `anthropic.Anthropic()`: same call, prepared replies."""
    queue = iter(replies)

    def create(**_request):
        content = [SimpleNamespace(**block) for block in next(queue)]
        wants_tool = any(b.type == "tool_use" for b in content)
        return SimpleNamespace(content=content, stop_reason="tool_use" if wants_tool else "end_turn")

    return SimpleNamespace(messages=SimpleNamespace(create=create))
