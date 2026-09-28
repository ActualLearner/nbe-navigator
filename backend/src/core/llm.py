"""In-house LLM client wrapper for Groq and Gemini.

Provides unified async streaming and non-streaming calls, replacing LangChain's
ChatGroq and GenericFakeChatModel.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from typing import Any, Sequence

from django.conf import settings


class LLMClient:
    """Base interface / implementation for LLM calls."""

    def __init__(
        self,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        reasoning_effort: str | None = "low",
        timeout: float | None = None,
        model_kwargs: dict[str, Any] | None = None,
    ):
        self.model = model or getattr(settings, "GROQ_MODEL", "llama-3.3-70b-versatile")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort
        self.timeout = timeout
        self.model_kwargs = model_kwargs or {}

    async def ainvoke(self, messages: list[dict[str, str]] | str) -> str:
        """Execute a non-streaming completion."""
        raise NotImplementedError

    async def astream(self, messages: list[dict[str, str]] | str) -> AsyncIterator[str]:
        """Stream chunks from the model."""
        raise NotImplementedError
        yield ""  # pragma: no cover


class GroqClient(LLMClient):
    """Direct client using the official groq Python SDK."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        from groq import AsyncGroq

        api_key = getattr(settings, "GROQ_API_KEY", None) or os.environ.get(
            "GROQ_API_KEY"
        )
        self._client = AsyncGroq(api_key=api_key, timeout=self.timeout)

    def _normalize_messages(
        self, messages: list[dict[str, str]] | str
    ) -> list[dict[str, str]]:
        if isinstance(messages, str):
            return [{"role": "user", "content": messages}]
        return messages

    async def ainvoke(self, messages: list[dict[str, str]] | str) -> str:
        msgs = self._normalize_messages(messages)
        call_kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": msgs,
            "temperature": self.temperature,
        }
        if self.max_tokens is not None:
            call_kwargs["max_tokens"] = self.max_tokens
        if self.reasoning_effort is not None:
            call_kwargs["reasoning_effort"] = self.reasoning_effort
        if "response_format" in self.model_kwargs:
            call_kwargs["response_format"] = self.model_kwargs["response_format"]

        response = await self._client.chat.completions.create(**call_kwargs)
        return response.choices[0].message.content or ""

    async def astream(self, messages: list[dict[str, str]] | str) -> AsyncIterator[str]:
        msgs = self._normalize_messages(messages)
        call_kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": msgs,
            "temperature": self.temperature,
            "stream": True,
        }
        if self.max_tokens is not None:
            call_kwargs["max_tokens"] = self.max_tokens
        if self.reasoning_effort is not None:
            call_kwargs["reasoning_effort"] = self.reasoning_effort
        if "response_format" in self.model_kwargs:
            call_kwargs["response_format"] = self.model_kwargs["response_format"]

        stream = await self._client.chat.completions.create(**call_kwargs)
        async for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta


class FakeLLMClient(LLMClient):
    """Deterministic in-memory LLM client for tests."""

    def __init__(self, responses: Sequence[str] | None = None, **kwargs):
        super().__init__(**kwargs)
        self._responses = list(responses or ["Mock response"])
        self._call_count = 0

    def _next_response(self) -> str:
        idx = min(self._call_count, len(self._responses) - 1)
        self._call_count += 1
        return self._responses[idx]

    async def ainvoke(self, messages: list[dict[str, str]] | str) -> str:
        return self._next_response()

    async def astream(self, messages: list[dict[str, str]] | str) -> AsyncIterator[str]:
        full_text = self._next_response()
        # Stream word by word or chunk by chunk
        words = full_text.split(" ")
        for i, word in enumerate(words):
            suffix = " " if i < len(words) - 1 else ""
            yield word + suffix
