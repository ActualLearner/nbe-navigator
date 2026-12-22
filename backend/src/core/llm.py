"""In-house LLM clients for Groq and Gemini, plus the provider fallback chain.

Call sites build clients with ``build_llm(chain)``: each call tries the chain's
``provider:model`` entries in order, so a rejected key, a rate limit or an
outage at one provider moves the call to the next instead of failing the chat.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import AsyncIterator, Iterator, Sequence
from typing import Any, NoReturn

from django.conf import settings

from core.gemini import open_client
from core.prompts import AIMessage

logger = logging.getLogger(__name__)


class LLMUnavailableError(RuntimeError):
    """No provider in the chain could serve the call right now.

    Every provider was unconfigured, cooling down, or failed with an
    availability error (rejected key, rate limit, outage, timeout). Callers
    doing batch work should stop the batch; a later run can succeed.
    """


class ProviderAuthError(LLMUnavailableError):
    """The provider rejected our credentials (401/403). Retrying cannot help."""


def _status(exc: BaseException) -> int | None:
    # groq errors carry ``status_code``; google-genai errors carry ``code``.
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    return None


def is_auth_error(exc: BaseException) -> bool:
    """True for SDK errors meaning the API key is missing, invalid or expired."""
    if isinstance(exc, ProviderAuthError):
        return True
    if _status(exc) in (401, 403):
        return True
    text = str(exc).lower()
    return "invalid api key" in text or "invalid_api_key" in text


_UNAVAILABLE_MARKERS = (
    "rate limit",
    "rate_limit",
    "resource_exhausted",
    "overloaded",
    "high demand",
    "unavailable",
)


def is_unavailable_error(exc: BaseException) -> bool:
    """True for transient provider errors: rate limits, 5xx, timeouts, no connection."""
    status = _status(exc)
    if status == 429 or (status is not None and status >= 500):
        return True
    # By name: groq raises httpx errors in its own classes, google-genai raises
    # httpx2 errors as they are. Both libraries derive them from TransportError.
    names = [cls.__name__ for cls in type(exc).__mro__]
    if any("Timeout" in name or "Connection" in name for name in names):
        return True
    if "TransportError" in names:
        return True
    text = str(exc).lower()
    return any(marker in text for marker in _UNAVAILABLE_MARKERS)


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

    def astream(self, messages: list[dict[str, str]] | str) -> AsyncIterator[str]:
        """Stream chunks from the model. Implementations are async generators."""
        raise NotImplementedError

    async def aclose(self) -> None:
        """Release any provider resources; most clients hold none."""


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
        # No SDK retries: on a 429 the SDK would wait out Retry-After while the
        # fallback chain could already be answering from another provider.
        self._client = AsyncGroq(api_key=api_key, timeout=self.timeout, max_retries=0)
        self._sync_client = Groq(api_key=api_key, timeout=self.timeout, max_retries=0)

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

    async def aclose(self) -> None:
        """Close the HTTP pools in the loop that opened them (#261)."""
        try:
            await self._client.close()
        finally:
            self._sync_client.close()


GEMINI_MIN_TIMEOUT_MS = 10_000


class GeminiClient(LLMClient):
    """Direct client using the official google-genai SDK for generation."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.model = (
            self.model
            or getattr(settings, "GEMINI_MODEL", None)
            or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        )
        from google.genai import types

        api_key = getattr(settings, "GOOGLE_API_KEY", None) or os.environ.get(
            "GOOGLE_API_KEY"
        )
        # The Gemini API rejects deadlines under 10 s with a 400, so a short
        # caller timeout (the router's 3 s) is raised to that floor.
        http_options = (
            types.HttpOptions(
                timeout=max(int(self.timeout * 1000), GEMINI_MIN_TIMEOUT_MS)
            )
            if self.timeout
            else None
        )
        self._client = open_client(api_key, http_options)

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
        # max_tokens is deliberately not sent as max_output_tokens: Gemini's
        # thinking tokens count against that cap, so a Groq-sized limit cuts
        # answers off mid-sentence (or returns no text at all).
        response_format = self.model_kwargs.get("response_format") or {}
        if response_format.get("type") == "json_object":
            config_kwargs["response_mime_type"] = "application/json"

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

    async def aclose(self) -> None:
        """Close the async SDK pool in the loop that opened it (#261)."""
        # genai creates the async client eagerly in Client.__init__; a
        # fake or older client may have no async side, and we must not create
        # one just to close it.
        aio = getattr(self._client, "aio", None)
        if aio is not None:
            await aio.aclose()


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


# ── Provider fallback chain ───────────────────────────────────────────────────

PROVIDERS: dict[str, type[LLMClient]] = {"groq": GroqClient, "gemini": GeminiClient}
# A stream yields this when a model broke off after its first words and the next one
# answers from the start.
RESTART = "\0"

_API_KEY_SETTINGS = {"groq": "GROQ_API_KEY", "gemini": "GOOGLE_API_KEY"}

# Per-process circuit state: entry ("provider:model") or whole provider -> the
# monotonic time it may be tried again. A provider is cooled down as a whole
# when its key is rejected (every model shares the key) and per model on rate
# limits (Groq and Gemini both meter each model separately).
_cooldowns: dict[str, float] = {}


def reset_cooldowns() -> None:
    """Forget every cooldown (tests, and after an operator rotates a key)."""
    _cooldowns.clear()


def parse_chain(entries: Sequence[str] | str) -> list[tuple[str, str]]:
    """Parse ``"groq:openai/gpt-oss-120b,gemini:gemini-2.5-flash"`` style chains.

    A bare model id (no ``provider:`` prefix) means Groq, the historical default.
    """
    if isinstance(entries, str):
        entries = entries.split(",")
    chain: list[tuple[str, str]] = []
    for raw in entries:
        entry = raw.strip()
        if not entry:
            continue
        provider, sep, model = entry.partition(":")
        if not sep:
            provider, model = "groq", entry
        provider = provider.strip().lower()
        if provider not in PROVIDERS:
            raise ValueError(
                f"Unknown LLM provider {provider!r} in chain entry {entry!r}"
            )
        if (provider, model.strip()) not in chain:
            chain.append((provider, model.strip()))
    return chain


def _has_api_key(provider: str) -> bool:
    return bool(getattr(settings, _API_KEY_SETTINGS[provider], ""))


class FallbackLLMClient(LLMClient):
    """Try each ``provider:model`` in order until one answers.

    - Any error moves the call to the next entry. Availability errors (rejected
      key, rate limit, 5xx, timeout) also cool the entry down for
      ``LLM_COOLDOWN_SECONDS`` (``LLM_AUTH_COOLDOWN_SECONDS`` for a rejected
      key), so later calls skip it without paying its latency.
    - Streams fall back only before their first token: once text has reached
      the user, a failure is raised rather than splicing two answers together.
    - When every entry fails, a request-specific error (e.g. 400/413) is
      re-raised as-is so callers can react to it; otherwise the call raises
      ``ProviderAuthError`` (every key rejected) or ``LLMUnavailableError``.
    """

    def __init__(self, chain: Sequence[str] | str, **kwargs):
        super().__init__(**kwargs)
        self.chain = parse_chain(chain)
        self._client_kwargs = kwargs
        self._clients: dict[str, LLMClient] = {}
        self.last_provider: str | None = None

    def _client_for(self, provider: str, model: str) -> LLMClient:
        key = f"{provider}:{model}"
        if key not in self._clients:
            self._clients[key] = PROVIDERS[provider](model=model, **self._client_kwargs)
        return self._clients[key]

    def _available(self) -> Iterator[tuple[str, LLMClient]]:
        for provider, model in self.chain:
            key = f"{provider}:{model}"
            now = time.monotonic()
            if not _has_api_key(provider):
                continue
            if max(_cooldowns.get(provider, 0), _cooldowns.get(key, 0)) > now:
                continue
            yield key, self._client_for(provider, model)

    async def aclose(self) -> None:
        """Close every provider client this chain actually built (#261)."""
        for key, client in self._clients.items():
            try:
                await client.aclose()
            except Exception as exc:
                logger.warning(
                    "LLM %s client failed to close (%s: %s)",
                    key,
                    type(exc).__name__,
                    str(exc)[:200],
                )

    def _record_failure(self, key: str, exc: BaseException) -> None:
        provider = key.split(":", 1)[0]
        if is_auth_error(exc):
            seconds = float(settings.LLM_AUTH_COOLDOWN_SECONDS)
            _cooldowns[provider] = time.monotonic() + seconds
            kind = "rejected the API key"
        elif is_unavailable_error(exc):
            seconds = float(settings.LLM_COOLDOWN_SECONDS)
            _cooldowns[key] = time.monotonic() + seconds
            kind = "is unavailable"
        else:
            seconds = 0.0
            kind = "failed"
        logger.warning(
            "LLM %s %s (%s: %s); cooling down %.0fs; trying the next provider",
            key,
            kind,
            type(exc).__name__,
            str(exc)[:200],
            seconds,
        )

    @staticmethod
    def _raise_exhausted(failures: list[BaseException]) -> NoReturn:
        request_errors = [
            exc
            for exc in failures
            if not (is_auth_error(exc) or is_unavailable_error(exc))
        ]
        if request_errors:
            raise request_errors[-1]
        if failures and all(is_auth_error(exc) for exc in failures):
            raise ProviderAuthError(
                f"Every LLM provider rejected its key: {failures[-1]}"
            ) from failures[-1]
        if failures:
            raise LLMUnavailableError(
                f"No LLM provider is available: {failures[-1]}"
            ) from failures[-1]
        raise LLMUnavailableError(
            "No LLM provider is available (all cooling down or unconfigured)"
        )

    def invoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        failures: list[BaseException] = []
        for key, client in self._available():
            try:
                result = client.invoke(messages)
            except Exception as exc:
                self._record_failure(key, exc)
                failures.append(exc)
                continue
            self.last_provider = key
            return result
        self._raise_exhausted(failures)

    async def ainvoke(self, messages: list[dict[str, str]] | str) -> AIMessage:
        failures: list[BaseException] = []
        for key, client in self._available():
            try:
                result = await client.ainvoke(messages)
            except Exception as exc:
                self._record_failure(key, exc)
                failures.append(exc)
                continue
            self.last_provider = key
            return result
        self._raise_exhausted(failures)

    async def astream(self, messages: list[dict[str, str]] | str) -> AsyncIterator[str]:
        """Stream the answer; ``RESTART`` means that what came before it is void."""
        failures: list[BaseException] = []
        broken = False
        for key, client in self._available():
            started = False
            try:
                async for token in client.astream(messages):
                    if not started:
                        started = True
                        self.last_provider = key
                        if broken:
                            yield RESTART
                    yield token
            except Exception as exc:
                self._record_failure(key, exc)
                failures.append(exc)
                broken = broken or started
                continue
            if started:
                return
            # An empty stream (e.g. a safety block) is a failure worth a retry
            # elsewhere, but not a reason to cool the provider down.
            logger.warning("LLM %s returned an empty stream; trying the next", key)
            failures.append(RuntimeError(f"{key} returned no text"))
        self._raise_exhausted(failures)


def build_llm(chain: Sequence[str] | str | None = None, **kwargs) -> FallbackLLMClient:
    """The client every call site uses: ``settings.LLM_CHAIN`` unless overridden."""
    return FallbackLLMClient(
        chain if chain is not None else settings.LLM_CHAIN, **kwargs
    )
