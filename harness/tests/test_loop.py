import asyncio

import pytest
from harness.agent import IterationLimit, arun
from harness.checkpoint.store import Checkpointer
from harness.context.accountant import ContextAccountant, ContextBudget
from harness.context.compactor import Compactor
from harness.context.handoff import handoff
from harness.messages import Message, ReasoningBlock, ToolCall, ToolResult, Transcript
from harness.observability.tracing import SessionContext
from harness.permissions.manager import PermissionManager, by_side_effect
from harness.providers.mock import MockProvider
from harness.subagents.spawner import SubagentSpawner
from harness.subagents.subagent import SubagentSpec
from harness.tools.decorator import async_tool, tool
from harness.tools.registry import ToolRegistry
from harness.tools.selector import ToolCatalog
from harness.tools.std import calc
from helpers import PaidMock, answer, calls


def writer(log):
    @tool(side_effects={"write"})
    def save(value: str) -> str:
        """Save a value."""
        log.append(value)
        return f"saved {value}"
    return save


def deny_all():
    return PermissionManager(by_side_effect(), human_prompt=lambda r: "deny")


def results(transcript):
    return [b for m in transcript.messages for b in m.blocks if isinstance(b, ToolResult)]


@pytest.mark.parametrize("wrap", [ToolCatalog, ToolRegistry])
async def test_permissions_apply_in_the_loop(wrap):
    log = []
    provider = MockProvider([calls(("1", "save", {"value": "x"})), answer()])
    run = await arun(provider, wrap([writer(log)]), "go", permission_manager=deny_all())
    assert log == []
    assert "permission denied" in results(run.transcript)[0].content


async def test_subagents_inherit_permissions():
    log = []
    provider = MockProvider([calls(("1", "save", {"value": "x"})), answer()])
    spawner = SubagentSpawner(provider, ToolCatalog([writer(log)]), permission_manager=deny_all())
    await spawner.spawn(SubagentSpec("o", "f", ["save"]))
    assert log == []


async def test_subagent_iteration_limit_is_enforced():
    provider = MockProvider([calls((str(i), "calc", {"expression": str(i)})) for i in range(9)])
    result = await SubagentSpawner(provider, ToolCatalog([calc])).spawn(
        SubagentSpec("o", "f", ["calc"], max_iterations=2))
    assert "IterationLimit" in result.error


@pytest.mark.parametrize("wrap", [ToolCatalog, ToolRegistry])
async def test_loop_detection_works_across_turns(wrap):
    same = [calls((str(i), "calc", {"expression": "1"})) for i in range(3)]
    run = await arun(MockProvider([*same, answer()]), wrap([calc]), "go")
    assert [r.is_error for r in results(run.transcript)] == [False, False, True]


async def test_truncated_answer_is_reported():
    run = await arun(MockProvider([answer("half a", stop_reason="max_tokens")]), ToolCatalog([]), "go")
    assert run.stop_reason == "max_tokens"


@pytest.mark.parametrize("reason,ends", [("max_tokens", False), ("refusal", True)])
async def test_tool_calls_from_an_unfinished_reply_do_not_run(reason, ends):
    log = []
    provider = MockProvider([calls(("1", "save", {"value": "x"}), stop_reason=reason), answer()])
    run = await arun(provider, ToolCatalog([writer(log)]), "go")
    assert log == []
    assert (run.stop_reason == "refusal") is ends


async def test_iteration_limit():
    provider = MockProvider([calls((str(i), "calc", {"expression": str(i)})) for i in range(5)])
    with pytest.raises(IterationLimit):
        await arun(provider, ToolCatalog([calc]), "go", max_iterations=2)


async def test_cancelled_tool_leaves_a_valid_transcript():
    started = asyncio.Event()

    @async_tool(side_effects={"read"})
    async def slow() -> str:
        """Wait."""
        started.set()
        await asyncio.sleep(60)
        return ""

    transcript = Transcript()
    provider = MockProvider([calls(("1", "slow", {}), ("2", "slow", {}))])
    task = asyncio.create_task(arun(provider, ToolCatalog([slow]), "go", transcript=transcript))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert [r.call_id for r in results(transcript)] == ["1", "2"]


# --- durability -----------------------------------------------------------

async def test_crash_before_checkpoint_does_not_repeat_the_side_effect(tmp_path):
    log = []
    store = Checkpointer(tmp_path / "s.db")

    class Crash(Exception):
        pass

    def crash(_result):
        raise Crash

    provider = MockProvider([calls(("a", "save", {"value": "x"}))])
    with pytest.raises(Crash):
        await arun(provider, ToolCatalog([writer(log)]), "go", system="S",
                   checkpointer=store, session_id="s", on_tool_result=crash)

    saved = Transcript.from_dict((await store.load_latest("s"))["transcript"])
    assert saved.system == "S"
    provider = MockProvider([calls(("b", "save", {"value": "x"})), answer()])
    run = await arun(provider, ToolCatalog([writer(log)]), "continue", transcript=saved,
                     checkpointer=store, session_id="s")
    assert log == ["x"]
    assert "already done as a" in results(run.transcript)[0].content


async def test_deliberate_repeat_after_a_checkpoint_runs(tmp_path):
    log = []
    turns = [calls((str(i), "save", {"value": v})) for i, v in enumerate("aba")]
    await arun(MockProvider([*turns, answer()]), ToolCatalog([writer(log)]), "go",
               checkpointer=Checkpointer(tmp_path / "s.db"))
    assert log == ["a", "b", "a"]


async def test_interrupted_call_is_reported_as_unknown(tmp_path):
    log = []
    store = Checkpointer(tmp_path / "s.db")
    key = store.compute_idempotency_key("s", "save", {"value": "x"})
    await store.record_tool_call_issued("s", "a", "save", {"value": "x"}, key)
    registry = ToolRegistry([writer(log)], checkpointer=store, session_id="s")
    result = await registry.adispatch("save", {"value": "x"}, "b")
    assert result.is_error and "unknown" in result.content and log == []


# --- context --------------------------------------------------------------

def long_transcript(turns=8, size=2000):
    t = Transcript()
    t.append(Message.user_text("task"))
    for i in range(turns):
        t.append(Message(role="assistant", blocks=[
            ReasoningBlock("", {"anthropic_content": [{"type": "text", "text": "x"}]}),
            ToolCall(f"{i}a", "calc", {}), ToolCall(f"{i}b", "calc", {})]))
        t.append(Message.tool_result(ToolResult(f"{i}a", "r" * size)))
        t.append(Message.tool_result(ToolResult(f"{i}b", "r" * size)))
    return t


async def compact(response, keep):
    accountant = ContextAccountant(budget=ContextBudget(window_size=1000, headroom=0))
    t = long_transcript()
    c = Compactor(accountant, MockProvider([response]), keep_recent_turns_on_summary=keep)
    return t, await c.compact_if_needed(t, [])


@pytest.mark.parametrize("keep", range(1, 8))
async def test_compaction_never_orphans_a_result(keep):
    t, _ = await compact(answer("summary"), keep)
    seen = set()
    for m in t.messages:
        for b in m.blocks:
            assert not isinstance(b, ReasoningBlock)
            if isinstance(b, ToolCall):
                seen.add(b.id)
            if isinstance(b, ToolResult):
                assert b.call_id in seen


async def test_unusable_summary_keeps_the_history():
    before = len(long_transcript())
    t, result = await compact(answer("cut o", stop_reason="max_tokens"), 3)
    assert len(t) == before and result.summarization_turns_replaced == 0


async def test_handoff_starts_fresh():
    fresh, _ = await handoff(MockProvider([answer("Goal: x")]), long_transcript())
    assert len(fresh) == 1 and "Goal: x" in fresh.messages[0].blocks[0].text


async def test_tracing_accepts_the_loop():
    run = await arun(PaidMock([answer()]), ToolCatalog([calc]), "go", session_context=SessionContext())
    assert run.cost_usd == pytest.approx((100 * 2 + 10 * 10) / 1e6)
