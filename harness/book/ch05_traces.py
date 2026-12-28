"""Chapter 5: fix the bug, then look at every step."""
import asyncio

from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from harness.agent import arun
from harness.observability.tracing import SessionContext, setup_tracing
from harness.tools.selector import ToolCatalog
from workshop import fix_the_bug, model, new_shop, shop_tools


def show(spans, parent=None, depth=0):
    """Print the spans as a tree, children below their parent."""
    level = [s for s in spans if (s.parent.span_id if s.parent else None) == parent]
    for span in sorted(level, key=lambda s: s.start_time):
        a = span.attributes
        note = ""
        if span.name == "gen_ai.completion":
            note = (f"in {a['gen_ai.usage.input_tokens']}"
                    f" (cached {a['harness.cache_read_tokens']})"
                    f", out {a['gen_ai.usage.output_tokens']}, ${a['harness.cost_usd']:.5f}")
        elif span.name == "tool.call":
            note = a["tool.name"] + (" FAILED" if a["tool.is_error"] else "")
        elif span.name == "agent.turn":
            note = f"#{a['harness.iteration']}"
        print("  " * depth + f"{span.name} {note}".rstrip())
        show(spans, span.context.span_id, depth + 1)


async def main():
    memory = InMemorySpanExporter()  # in production: an OTLP exporter
    setup_tracing(exporter=SimpleSpanProcessor(memory))
    result = await arun(
        model(fix_the_bug), ToolCatalog(shop_tools(new_shop())),
        "A test fails. Find the bug and fix it.", session_context=SessionContext(),
    )
    show(memory.get_finished_spans())
    print(f"total ${result.cost_usd:.5f} in {result.iterations_used} turns")


asyncio.run(main())
