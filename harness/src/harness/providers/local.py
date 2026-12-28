"""LocalProvider — OpenAI-compatible endpoint adapter (Ch 3, Ch 22).

For open-source models served through a local endpoint (llama.cpp, vLLM,
Ollama, LM Studio, …), we use OpenAI-compatible mode — the de facto
standard for OSS servers. The adapter is a thin subclass that points an
`AsyncOpenAI` client at a configurable base URL and reuses every
translation routine from `OpenAIProvider`.
"""

from __future__ import annotations

from typing import Any

from .openai import OpenAIProvider


class LocalProvider(OpenAIProvider):
    """OpenAI-compatible adapter for locally-hosted models."""

    name: str = "local"

    def __init__(
        self,
        model: str = "llama-3.1-8b-instruct",
        base_url: str = "http://localhost:8000/v1",
        api_key: str = "not-needed",
        client: Any | None = None,
        max_output_tokens: int = 4096,
    ) -> None:
        if client is None:
            # Import the specific symbol so there's no ambiguity with the
            # sibling module `harness.providers.openai`.
            from openai import AsyncOpenAI  # external SDK

            client = AsyncOpenAI(base_url=base_url, api_key=api_key)
        super().__init__(model=model, client=client, max_output_tokens=max_output_tokens)
