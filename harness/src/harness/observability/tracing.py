"""OpenTelemetry-based instrumentation — Chapter 18.

A thin wrapper so the rest of the harness doesn't sprinkle
`tracer.start_as_current_span(...)` through every module. The public surface is:

  - `setup_tracing(service_name, exporter)`: idempotent global setup.
  - `SessionContext(session_id, task_id, agent_id)`: correlation anchor.
  - `span(name, ctx, **attrs)`: contextmanager that yields an OTel Span.
  - `tracer()`: lower-level access when you want raw OTel.
  - `reset_tracing()`: test helper — tears down the provider so the next
    `setup_tracing(...)` actually takes effect.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator
from uuid import uuid4

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SpanProcessor,
)
from opentelemetry.trace import Span, Status, StatusCode, Tracer


# Module-level provider so repeated `setup_tracing` calls are safe no-ops.
_provider: TracerProvider | None = None


def setup_tracing(
    service_name: str = "agent-harness",
    exporter: SpanProcessor | None = None,
) -> None:
    """Initialize OTel once per process.

    Idempotent: repeated calls are no-ops. This matters when the harness
    runs inside an already-instrumented process (a CI runner, a web
    service). If you want a fresh provider in a test, call `reset_tracing`
    first.
    """
    global _provider
    if _provider is not None:
        return
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(
        exporter if exporter is not None else BatchSpanProcessor(ConsoleSpanExporter())
    )
    trace.set_tracer_provider(provider)
    _provider = provider


def reset_tracing() -> None:
    """Test helper: drop the global provider so the next `setup_tracing`
    installs a fresh one. Not intended for production code — OTel does not
    support clean teardown and the previous provider will remain referenced
    in tracer instances that captured it."""
    global _provider
    if _provider is not None:
        try:
            _provider.shutdown()
        except Exception:  # noqa: BLE001 — best-effort teardown
            pass
    _provider = None


@dataclass
class SessionContext:
    """Per-session identifiers carried through every span.

    `session_id` is the top-level correlation key. `task_id` distinguishes
    tasks within a session (the harness currently uses one per `arun` call).
    `agent_id` distinguishes the root agent from its sub-agents — sub-agents
    inherit session/task and get their own `agent_id`.
    """

    session_id: str = field(default_factory=lambda: str(uuid4()))
    task_id: str = field(default_factory=lambda: str(uuid4()))
    agent_id: str = "root"

    def subagent(self, agent_id: str) -> SessionContext:
        """Derive a child context for a sub-agent: shares session/task,
        gets its own `agent_id`."""
        return SessionContext(
            session_id=self.session_id,
            task_id=self.task_id,
            agent_id=agent_id,
        )


def tracer() -> Tracer:
    """The harness's tracer. Lazy so `setup_tracing` is optional in tests
    (OTel's default NoOpTracer is fine for uninstrumented runs)."""
    return trace.get_tracer("harness")


@contextmanager
def span(name: str, ctx: SessionContext, **attrs: object) -> Iterator[Span]:
    """Open a span with the standard harness correlation attributes.

    Attributes passed via `**attrs` are set after the correlation keys, so
    a caller-provided `harness.session_id` would override the context's
    value (useful in tests; uncommon in production).

    Exceptions within the block are recorded and re-raised; the span is
    marked ERROR so downstream tools know the op failed.
    """
    t = tracer()
    with t.start_as_current_span(name) as current:
        current.set_attribute("harness.session_id", ctx.session_id)
        current.set_attribute("harness.task_id", ctx.task_id)
        current.set_attribute("harness.agent_id", ctx.agent_id)
        for key, value in attrs.items():
            current.set_attribute(key, value)
        try:
            yield current
        except Exception as exc:
            current.set_status(Status(StatusCode.ERROR, str(exc)))
            current.record_exception(exc)
            raise
