import asyncio

import pytest
from harness.agent import arun
from harness.cost.enforcer import BudgetEnforcer, BudgetExceeded
from harness.cost.pricing import PRICES, Usage, price_for
from harness.evals.ablation import ablate
from harness.evals.runner import EvalCase, EvalResult, EvalRunner, cost_per_success
from harness.plans.evaluator import Verdict, generate_until_accepted
from harness.subagents.spawner import SubagentSpawner
from harness.subagents.subagent import SubagentSpec
from harness.tools.selector import ToolCatalog
from harness.tools.std import calc
from helpers import PaidMock, answer, calls

SONNET = "claude-sonnet-5-6"


def test_cached_tokens_use_their_own_rates():
    usage = Usage(input_tokens=100_000, output_tokens=0, cache_read_tokens=90_000, cache_write_tokens=10_000)
    assert price_for(SONNET).cost(usage) == pytest.approx(0.09 * 0.1 + 0.01 * 2.5)


def test_long_prompts_pay_the_higher_tier_for_everything():
    haiku = price_for("claude-haiku-5-5")
    assert haiku.cost(Usage(100_000, 0)) == pytest.approx(0.01)
    assert haiku.cost(Usage(100_001, 0)) == pytest.approx(0.0500005)


def test_unknown_models_are_priced_high_and_local_ones_free():
    assert price_for("new-model").output == max(p.output for p in PRICES.values())
    assert price_for("qwen", "local").output == 0


async def test_call_that_does_not_fit_never_happens():
    provider = PaidMock([answer()])
    with pytest.raises(BudgetExceeded):
        await arun(provider, ToolCatalog([calc]), "go", budget_enforcer=BudgetEnforcer(0.0001))
    assert provider.requests == []


async def test_loop_bills_the_model_and_clears_reservations():
    budget = BudgetEnforcer(1.0)
    run = await arun(PaidMock([answer()]), ToolCatalog([]), "go", budget_enforcer=budget)
    assert budget.spent_usd == pytest.approx(run.cost_usd) == pytest.approx(0.0003)
    assert budget.reserved_usd == 0


async def test_failed_call_releases_its_reservation():
    budget = BudgetEnforcer(1.0)
    with pytest.raises(RuntimeError):
        await arun(PaidMock([]), ToolCatalog([]), "go", budget_enforcer=budget)
    assert (budget.spent_usd, budget.reserved_usd) == (0, 0)


async def test_interrupted_call_is_still_billed():
    class Hanging(PaidMock):
        async def astream(self, transcript, tools):
            async for event in super().astream(transcript, tools):
                yield event
                await asyncio.sleep(60)

    budget = BudgetEnforcer(1.0)
    task = asyncio.create_task(arun(Hanging([answer("partial text")]), ToolCatalog([]), "go", budget_enforcer=budget))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert budget.spent_usd > 0 and budget.reserved_usd == 0


async def test_parallel_agents_cannot_share_the_last_dollar():
    tenant = BudgetEnforcer(0.025, scope="tenant")
    tasks = [BudgetEnforcer(1.0, parent=tenant).reserve(SONNET, 0, 1000) for _ in range(5)]
    done = await asyncio.gather(*tasks, return_exceptions=True)
    assert sum(isinstance(d, float) for d in done) == 2
    assert sum(isinstance(d, BudgetExceeded) for d in done) == 3


async def test_subagents_spend_the_parents_budget():
    budget = BudgetEnforcer(1.0)
    spawner = SubagentSpawner(PaidMock([answer()]), ToolCatalog([calc]), budget_enforcer=budget)
    await spawner.spawn(SubagentSpec("o", "f", ["calc"]))
    assert budget.spent_usd > 0


async def test_thresholds_labels_and_increase():
    crossed, records = [], []

    async def grant(_budget, needed):
        return 1.0

    tenant = BudgetEnforcer(10, scope="tenant", labels={"tenant": "acme"})
    task = BudgetEnforcer(0.02, parent=tenant, labels={"feature": "search"}, on_record=records.append,
                          on_threshold=lambda t, _b: crossed.append(t), request_increase=grant)
    task.record(SONNET, Usage(0, 1700))
    assert crossed == [0.5, 0.8]
    assert records[0].labels == {"tenant": "acme", "feature": "search"}
    await task.reserve(SONNET, 0, 1000)
    assert task.max_usd == pytest.approx(1.02)


async def test_daily_window_resets():
    now = [0.0]
    day = BudgetEnforcer(0.01, window_seconds=86400, clock=lambda: now[0])
    day.record(SONNET, Usage(0, 1000))
    with pytest.raises(BudgetExceeded):
        await day.reserve(SONNET, 0, 100)
    now[0] = 86400
    await day.reserve(SONNET, 0, 100)


async def test_eval_runner_reports_cost_per_success():
    runner = EvalRunner(PaidMock([
        calls(("1", "calc", {"expression": "1"})), answer("1"), answer("wrong"),
    ]), ToolCatalog([calc]))
    results = [await runner.run_one(EvalCase("c", "d", "go", check_answer=lambda a: a == "1")) for _ in range(2)]
    assert [r.passed for r in results] == [True, False]
    assert cost_per_success(results) == pytest.approx(0.0009)


async def test_ablation_compares_each_component():
    async def suite(parts):
        return [EvalResult("c", "planner" in parts, [], "", 0, 0, 0, 0.1 * len(parts))]

    rows = await ablate(frozenset({"planner", "reset"}), suite)
    assert [(r.removed, r.pass_rate) for r in rows] == [("(nothing)", 1), ("planner", 0), ("reset", 1)]


async def test_evaluator_feedback_reaches_the_generator():
    seen = []

    async def generate(feedback):
        seen.append(feedback)
        return f"draft {len(seen)}"

    async def evaluate(artifact):
        return Verdict(artifact == "draft 2", "fix it")

    outcome = await generate_until_accepted(generate, evaluate)
    assert seen == ["", "fix it"] and outcome.accepted and outcome.rounds == 2
