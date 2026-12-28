"""Generator and evaluator as separate agents (Chapter 15)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Verdict:
    passed: bool
    feedback: str


@dataclass(frozen=True)
class Outcome:
    artifact: str
    accepted: bool
    rounds: int
    feedback: str


# snippet: generate_until_accepted
async def generate_until_accepted(
    generate: Callable[[str], Awaitable[str]],
    evaluate: Callable[[str], Awaitable[Verdict]],
    max_rounds: int = 3,
) -> Outcome:
    """Alternate two agents until the evaluator accepts or rounds run out.

    `generate` receives the last feedback. `evaluate` receives only the
    artifact, never the generator's reasoning, so it cannot be talked into it.
    """
    if max_rounds < 1:
        raise ValueError("max_rounds must be at least 1")
    artifact, verdict, round_number = "", Verdict(False, ""), 0
    feedback = ""
    for round_number in range(1, max_rounds + 1):
        artifact = await generate(feedback)
        verdict = await evaluate(artifact)
        feedback = verdict.feedback
        if verdict.passed:
            break
    return Outcome(artifact, verdict.passed, round_number, feedback)
# endsnippet
