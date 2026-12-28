"""Memory, skills, sandbox arguments, version comparison, user-named targets."""
from datetime import date

import pytest

from harness.context.accountant import ContextAccountant, ContextBudget
from harness.context.compactor import Compactor
from harness.evals.compare import compare, in_canary, interval
from harness.memory import INDEX_LIMIT, Memory, Note
from harness.messages import Message, TextBlock, ToolCall, ToolResult, Transcript
from harness.permissions.manager import PermissionRequest, named_by_user
from harness.providers.mock import MockProvider
from harness.skills import find_skills, skill_tool
from helpers import answer


def note(topic, **kw):
    return Note(topic, kw.get("summary", "s"), "t", "test", "2026-12-28")


def test_memory_cannot_leave_its_folder(tmp_path):
    memory = Memory(tmp_path / "m")
    for topic in ("../x", "a/b", "", "A", ".hidden"):
        with pytest.raises(ValueError):
            memory.write(note(topic))
        with pytest.raises(ValueError):
            memory.read(topic)


def test_memory_index_stays_short(tmp_path):
    memory = Memory(tmp_path)
    for i in range(INDEX_LIMIT + 5):
        memory.write(note(f"n{i:03}"))
    lines = memory.index().splitlines()
    assert len(lines) == INDEX_LIMIT + 1 and "5 more" in lines[-1]
    assert memory.review(lambda n: n.topic != "n001") == ["n001"]
    assert "n001" not in [n.topic for n in memory.notes()]


def test_memory_summary_is_one_line(tmp_path):
    write = Memory(tmp_path).as_tools(lambda: date(2026, 1, 1))[1]
    with pytest.raises(ValueError):
        write.run(topic="a", summary="x\ny", text="", source="")


def test_skill_files_stay_in_the_folder(tmp_path):
    folder = tmp_path / "one"
    folder.mkdir()
    (folder / "SKILL.md").write_text("---\nname: one\ndescription: first: thing\n---\nbody")
    (tmp_path / "secret").write_text("x")
    skills = find_skills(tmp_path)
    assert skills["one"].description == "first: thing"
    load = skill_tool(skills)
    assert "body" in load.run(name="one")
    for args in ({"name": "two"}, {"name": "one", "file": "../secret"}):
        with pytest.raises(ValueError):
            load.run(**args)


def test_compare_is_symmetric_and_exact():
    old = {str(i): i < 10 for i in range(20)}
    assert compare(old, old).p_value == 1.0
    new = {k: True for k in old}
    assert compare(old, new).p_value == pytest.approx(2 / 2**10)
    assert compare(old, new).p_value == compare(new, old).p_value
    with pytest.raises(ValueError):
        compare(old, {})


def test_interval_and_canary():
    low, high = interval(15, 20)
    assert (round(low, 2), round(high, 2)) == (0.53, 0.89)
    assert interval(20, 20)[1] == 1.0
    assert not in_canary("u", "r", 0) and in_canary("u", "r", 100)


@pytest.mark.parametrize("to, decision", [
    ("anna@shop.example", "allow"), ("ANNA@shop.example", "allow"),
    ("eve@evil.example", "ask"), ("na@shop.example", "ask"),
    ("anna@shop.example, eve@evil.example", "ask"),
])
def test_only_named_targets_pass(to, decision):
    policy = named_by_user("Mail anna@shop.example.", "to")
    assert policy(PermissionRequest("send", {"to": to}, frozenset())).decision == decision


async def test_compaction_keeps_what_the_user_wrote():
    chat = Transcript()
    chat.append(Message.user_text("task"))
    for i in range(10):
        chat.append(Message.assistant_tool_call(ToolCall(str(i), "x", {})))
        chat.append(Message.tool_result(ToolResult(str(i), "r" * 2000)))
        if i % 3 == 0:
            chat.append(Message.user_text(f"rule {i}"))
    accountant = ContextAccountant(budget=ContextBudget(window_size=1000, headroom=0))
    compactor = Compactor(accountant, MockProvider([answer("one"), answer("two")]))
    for _ in range(2):  # a second compaction must not lose them either
        await compactor.compact_if_needed(chat, [])
        texts = [b.text for m in chat.messages for b in m.blocks if isinstance(b, TextBlock)]
        assert {"task", "rule 0", "rule 3", "rule 6", "rule 9"} <= set(texts)
        assert sum(t.startswith("[session summary") for t in texts) == 1


async def test_parallel_agents_never_pass_the_shared_cap():
    import asyncio

    from harness.cost.enforcer import BudgetEnforcer, BudgetExceeded
    from harness.cost.pricing import Usage

    day = BudgetEnforcer(1.00, scope="day", thresholds=())

    async def agent(number):
        task = BudgetEnforcer(0.50, parent=day, thresholds=())
        for turn in range(50):
            try:
                held = await task.reserve("claude-opus-5-6", 20_000, 4_000)
            except BudgetExceeded:
                return
            await asyncio.sleep(0.0001 * ((number + turn) % 3))
            task.settle(held, "claude-opus-5-6", Usage(20_000, 4_000))
            assert day.spent_usd <= day.max_usd

    await asyncio.gather(*(agent(i) for i in range(10)))
    assert 0.8 < day.spent_usd <= 1.00
