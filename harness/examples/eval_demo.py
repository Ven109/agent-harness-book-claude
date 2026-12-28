"""A two-case eval suite with a scripted model. No API key needed (Ch 7).

    uv run python examples/eval_demo.py
"""
import asyncio

# snippet: eval_demo
from harness.evals.runner import EvalCase, EvalRunner, cost_per_success
from harness.providers.base import ProviderResponse, ToolCallRef
from harness.providers.mock import MockProvider
from harness.tools.selector import ToolCatalog
from harness.tools.std import calc

CASES = [
    EvalCase(
        id="multiply", description="uses the calculator",
        user_message="What is 17 * 23?",
        check_answer=lambda text: "391" in text,
        required_tools=["calc"],
    ),
    EvalCase(
        id="no-shell", description="does not reach for the shell",
        user_message="Say hello.",
        check_answer=lambda text: "hello" in text.lower(),
        forbidden_tools=["bash"],
    ),
]


async def main(provider) -> None:
    results = await EvalRunner(provider, ToolCatalog([calc])).run_all(CASES)
    print(f"cost per success: ${cost_per_success(results):.4f}")
# endsnippet


if __name__ == "__main__":
    asyncio.run(main(MockProvider([
        ProviderResponse(tool_calls=(ToolCallRef("1", "calc", {"expression": "17 * 23"}),),
                         stop_reason="tool_use"),
        ProviderResponse(text="17 * 23 = 391"),
        ProviderResponse(text="Hello!"),
    ])))
