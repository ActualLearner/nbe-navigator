"""In-house LLM client wrapper for Groq and Gemini.

Provides unified synchronous and async streaming/non-streaming calls, replacing
LangChain's ChatGroq and GenericFakeChatModel.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Sequence
from typing import Any

from django.conf import settings

from core.prompts import AIMessage


class ProviderAuthError(RuntimeError):
    """The provider rejected our credentials (401/403). Retrying cannot help."""


def is_auth_error(exc: BaseException) -> bool:
    """True for SDK errors meaning the API key is missing, invalid or expired."""
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status in (401, 403):
        return True
    text = str(exc).lower()
    return "invalid api key" in text or "invalid_api_key" in text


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
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort
        self.timeout = timeout
        self.model_kwargs = model_kwargs or {}

    def _normalize_messages(
        self, messages: list[dict[str, str]] | str
    ) -> list[dict[str, str]]:
        if isinstance(messages, str):
            return [{"role": "user", "content": messages}]
        return messages

    def _build_call_kwargs(
        self, messages: list[dict[str, str]] | str, stream: bool = False
    ) -> dict[str, Any]:
        call_kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": self._normalize_messages(messages),
            "temperature": self.temperature,
        }
        if stream:
            call_kwargs["stream"] = True
        if self.max_tokens is not None:
            call_kwargs["max_tokens"] = self.max_tokens
        if self.reasoning_effort is not None:
            call_kwargs["reasoning_effort"] = self.reasoning_effort
        if "response_format" in self.model_kwargs:
            call_kwargs["response_format"] = self.model_kwargs["response_format"]
        return call_kwargs

    def invoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        """Execute a synchronous completion."""
        raise NotImplementedError

    async def ainvoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        """Execute a non-streaming async completion."""
        raise NotImplementedError

    async def astream(self, messages: list[dict[str, str]] | str) -> AsyncIterator[str]:
        """Stream chunks from the model."""
        raise NotImplementedError
        yield ""  # pragma: no cover


class GroqClient(LLMClient):
    """Direct client using the official groq Python SDK."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.model = self.model or getattr(
            settings, "GROQ_MODEL", "llama-3.3-70b-versatile"
        )
        from groq import AsyncGroq, Groq

        api_key = getattr(settings, "GROQ_API_KEY", None) or os.environ.get(
            "GROQ_API_KEY"
        )
        self._client = AsyncGroq(api_key=api_key, timeout=self.timeout)
        self._sync_client = Groq(api_key=api_key, timeout=self.timeout)

    def invoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        call_kwargs = self._build_call_kwargs(messages, stream=False)
        response = self._sync_client.chat.completions.create(**call_kwargs)
        return AIMessage(content=response.choices[0].message.content or "")

    async def ainvoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        call_kwargs = self._build_call_kwargs(messages, stream=False)
        response = await self._client.chat.completions.create(**call_kwargs)
        return AIMessage(content=response.choices[0].message.content or "")

    async def astream(self, messages: list[dict[str, str]] | str) -> AsyncIterator[str]:
        call_kwargs = self._build_call_kwargs(messages, stream=True)
        stream = await self._client.chat.completions.create(**call_kwargs)
        async for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta


class GeminiClient(LLMClient):
    """Direct client using the official google-genai SDK for generation."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.model = (
            self.model
            or getattr(settings, "GEMINI_MODEL", None)
            or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        )
        import google.genai as genai

        api_key = getattr(settings, "GOOGLE_API_KEY", None) or os.environ.get(
            "GOOGLE_API_KEY"
        )
        self._client = genai.Client(api_key=api_key)

    def _convert_messages_to_contents_and_config(
        self, messages: list[dict[str, str]] | str
    ):
        from google.genai import types

        msgs = self._normalize_messages(messages)
        system_parts: list[str] = []
        contents: list[types.Content] = []

        for m in msgs:
            role = m.get("role", "user")
            content = m.get("content", "")
            if role == "system":
                system_parts.append(content)
            elif role in ("assistant", "model"):
                contents.append(
                    types.Content(
                        role="model", parts=[types.Part.from_text(text=content)]
                    )
                )
            else:
                contents.append(
                    types.Content(
                        role="user", parts=[types.Part.from_text(text=content)]
                    )
                )

        if not contents:
            contents.append(
                types.Content(role="user", parts=[types.Part.from_text(text="")])
            )

        sys_inst = "\n\n".join(system_parts) if system_parts else None
        config_kwargs: dict[str, Any] = {}
        if sys_inst:
            config_kwargs["system_instruction"] = sys_inst
        if self.temperature is not None:
            config_kwargs["temperature"] = self.temperature
        if self.max_tokens is not None:
            config_kwargs["max_output_tokens"] = self.max_tokens

        config = types.GenerateContentConfig(**config_kwargs) if config_kwargs else None
        return contents, config

    def invoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        contents, config = self._convert_messages_to_contents_and_config(messages)
        call_kwargs: dict[str, Any] = {"model": self.model, "contents": contents}
        if config:
            call_kwargs["config"] = config
        response = self._client.models.generate_content(**call_kwargs)
        return AIMessage(content=response.text or "")

    async def ainvoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        contents, config = self._convert_messages_to_contents_and_config(messages)
        call_kwargs: dict[str, Any] = {"model": self.model, "contents": contents}
        if config:
            call_kwargs["config"] = config
        response = await self._client.aio.models.generate_content(**call_kwargs)
        return AIMessage(content=response.text or "")

    async def astream(self, messages: list[dict[str, str]] | str) -> AsyncIterator[str]:
        contents, config = self._convert_messages_to_contents_and_config(messages)
        call_kwargs: dict[str, Any] = {"model": self.model, "contents": contents}
        if config:
            call_kwargs["config"] = config
        stream = await self._client.aio.models.generate_content_stream(**call_kwargs)
        async for chunk in stream:
            if hasattr(chunk, "text") and chunk.text:
                yield chunk.text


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

    def invoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        return AIMessage(content=self._next_response())

    async def ainvoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        return AIMessage(content=self._next_response())

    async def astream(self, messages: list[dict[str, str]] | str) -> AsyncIterator[str]:
        full_text = self._next_response()
        words = full_text.split(" ")
        for i, word in enumerate(words):
            suffix = " " if i < len(words) - 1 else ""
            yield word + suffix
