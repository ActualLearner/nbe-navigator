"""Provider fallback chain: Groq → Gemini without failing the chat (#228)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.conf import settings
from django.test import SimpleTestCase, override_settings
from google.genai import types

from core import llm
from core.embeddings import GoogleGenAIEmbeddings
from core.gemini import open_client
from core.llm import (
    RESTART,
    FallbackLLMClient,
    LLMClient,
    LLMUnavailableError,
    ProviderAuthError,
    parse_chain,
)
from core.prompts import AIMessage


class SdkError(Exception):
    def __init__(self, status_code: int, message: str = ""):
        super().__init__(message or f"Error code: {status_code}")
        self.status_code = status_code


class ScriptedClient(LLMClient):
    """Fake provider: SCRIPT[model] is text, a token list, or an exception.

    A list may end with an exception to fail mid-stream.
    """

    SCRIPT: dict[str, object] = {}
    calls: list[str] = []

    def _behaviour(self):
        ScriptedClient.calls.append(self.model)
        return ScriptedClient.SCRIPT[self.model]

    def invoke(self, messages):
        behaviour = self._behaviour()
        if isinstance(behaviour, BaseException):
            raise behaviour
        return AIMessage(
            content="".join(behaviour) if isinstance(behaviour, list) else behaviour
        )

    async def ainvoke(self, messages):
        return self.invoke(messages)

    async def astream(self, messages) -> AsyncIterator[str]:
        behaviour = self._behaviour()
        if isinstance(behaviour, BaseException):
            raise behaviour
        for item in behaviour if isinstance(behaviour, list) else [behaviour]:
            if isinstance(item, BaseException):
                raise item
            yield item


CHAIN = "groq:big,gemini:flash,groq:small"


@override_settings(
    GROQ_API_KEY="groq-key",
    GOOGLE_API_KEY="google-key",
    LLM_COOLDOWN_SECONDS=60,
    LLM_AUTH_COOLDOWN_SECONDS=600,
)
class FallbackChainTests(SimpleTestCase):
    def setUp(self):
        llm.reset_cooldowns()
        self.addCleanup(llm.reset_cooldowns)
        ScriptedClient.calls = []
        ScriptedClient.SCRIPT = {
            "big": "groq answer",
            "flash": "gemini answer",
            "small": "small answer",
        }
        patcher = patch.dict(
            llm.PROVIDERS, {"groq": ScriptedClient, "gemini": ScriptedClient}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def chain_client(self, chain=CHAIN) -> FallbackLLMClient:
        return FallbackLLMClient(chain, temperature=0)

    def stream(self, client) -> list[str]:
        async def collect():
            return [token async for token in client.astream("hi")]

        return async_to_sync(collect)()

    def test_primary_answers_when_healthy(self):
        client = self.chain_client()
        self.assertEqual(client.invoke("hi").content, "groq answer")
        self.assertEqual(
            (ScriptedClient.calls, client.last_provider), (["big"], "groq:big")
        )

    def test_rejected_key_cools_down_the_whole_provider(self):
        ScriptedClient.SCRIPT["big"] = SdkError(401, "Invalid API Key")
        client = self.chain_client()
        self.assertEqual(client.invoke("hi").content, "gemini answer")
        # The next call skips every Groq model: they share the rejected key.
        ScriptedClient.SCRIPT["flash"] = SdkError(429, "RESOURCE_EXHAUSTED")
        with self.assertRaises(LLMUnavailableError):
            client.invoke("hi")
        self.assertEqual(ScriptedClient.calls, ["big", "flash", "flash"])

    def test_rate_limit_cools_down_only_that_model(self):
        ScriptedClient.SCRIPT["big"] = SdkError(429, "rate_limit_exceeded")
        ScriptedClient.SCRIPT["flash"] = SdkError(503, "high demand")
        client = self.chain_client()
        self.assertEqual(client.invoke("hi").content, "small answer")
        self.assertEqual(client.invoke("hi").content, "small answer")
        self.assertEqual(ScriptedClient.calls, ["big", "flash", "small", "small"])

    def test_cooldown_expires(self):
        ScriptedClient.SCRIPT["big"] = SdkError(429)
        client = self.chain_client("groq:big,gemini:flash")
        with patch("core.llm.time.monotonic", return_value=1000.0):
            client.invoke("hi")
        ScriptedClient.SCRIPT["big"] = "recovered"
        with patch("core.llm.time.monotonic", return_value=1061.0):
            self.assertEqual(client.invoke("hi").content, "recovered")

    def test_request_error_moves_on_without_cooldown_and_is_reraised(self):
        too_big = SdkError(413, "Payload Too Large")
        ScriptedClient.SCRIPT.update(
            big=too_big, flash=SdkError(400, "bad"), small=SdkError(429)
        )
        with self.assertRaises(SdkError) as raised:
            self.chain_client().invoke("hi")
        # The caller sees the request-specific error (here Gemini's 400), so
        # it can react, e.g. the summarizer shrinks the input on a 413.
        self.assertEqual(raised.exception.status_code, 400)
        ScriptedClient.SCRIPT.update(big="ok now")
        self.assertEqual(self.chain_client().invoke("hi").content, "ok now")

    def test_every_key_rejected_raises_provider_auth_error(self):
        ScriptedClient.SCRIPT.update(big=SdkError(401), flash=SdkError(403))
        with self.assertRaises(ProviderAuthError):
            self.chain_client("groq:big,gemini:flash").invoke("hi")

    def test_all_cooling_down_fails_fast_without_calls(self):
        ScriptedClient.SCRIPT.update(
            big=SdkError(429), flash=TimeoutError("read timeout"), small=SdkError(500)
        )
        with self.assertRaises(LLMUnavailableError):
            self.chain_client().invoke("hi")
        ScriptedClient.calls = []
        with self.assertRaisesMessage(LLMUnavailableError, "cooling down"):
            self.chain_client().invoke("hi")
        self.assertEqual(ScriptedClient.calls, [])

    @override_settings(GOOGLE_API_KEY="")
    def test_unconfigured_provider_is_skipped(self):
        ScriptedClient.SCRIPT["big"] = SdkError(429)
        self.assertEqual(self.chain_client().invoke("hi").content, "small answer")
        self.assertNotIn("flash", ScriptedClient.calls)

    def test_async_invoke_falls_back(self):
        ScriptedClient.SCRIPT["big"] = SdkError(401)
        result = async_to_sync(self.chain_client().ainvoke)("hi")
        self.assertEqual(result.content, "gemini answer")

    def test_stream_falls_back_before_the_first_token(self):
        ScriptedClient.SCRIPT["big"] = SdkError(429)
        ScriptedClient.SCRIPT["flash"] = ["Gem", "ini"]
        client = self.chain_client()
        self.assertEqual(self.stream(client), ["Gem", "ini"])
        self.assertEqual(client.last_provider, "gemini:flash")

    def test_a_broken_stream_starts_over_on_the_next_provider(self):
        ScriptedClient.SCRIPT["big"] = ["Partial ", SdkError(503, "high demand")]
        ScriptedClient.SCRIPT["flash"] = SdkError(429)
        ScriptedClient.SCRIPT["small"] = ["Whole ", "answer"]
        client = self.chain_client()
        self.assertEqual(self.stream(client), ["Partial ", RESTART, "Whole ", "answer"])
        self.assertEqual(client.last_provider, "groq:small")

    def test_a_broken_stream_without_another_provider_is_unavailable(self):
        ScriptedClient.SCRIPT["big"] = ["Partial ", SdkError(503, "high demand")]
        ScriptedClient.SCRIPT["flash"] = ScriptedClient.SCRIPT["small"] = SdkError(429)
        with self.assertRaises(LLMUnavailableError):
            self.stream(self.chain_client())

    def test_empty_stream_tries_the_next_provider(self):
        ScriptedClient.SCRIPT["big"] = []
        self.assertEqual(self.stream(self.chain_client()), ["gemini answer"])
        # An empty reply is not an outage: Groq is not cooled down.
        ScriptedClient.SCRIPT["big"] = "back"
        self.assertEqual(self.chain_client().invoke("hi").content, "back")


class ParseChainTests(SimpleTestCase):
    def test_bare_model_means_groq_and_duplicates_collapse(self):
        self.assertEqual(
            parse_chain(
                "openai/gpt-oss-120b, gemini:gemini-2.5-flash,groq:openai/gpt-oss-120b,"
            ),
            [("groq", "openai/gpt-oss-120b"), ("gemini", "gemini-2.5-flash")],
        )

    def test_unknown_provider_is_a_configuration_error(self):
        with self.assertRaisesMessage(ValueError, "openai"):
            parse_chain("openai:gpt-5")

    def test_default_chain_parses_and_ends_on_other_providers(self):
        chain = parse_chain(settings.LLM_CHAIN)
        self.assertEqual(chain[0], ("groq", settings.GROQ_MODEL))
        self.assertIn(("gemini", settings.GEMINI_MODEL), chain)
        parse_chain(settings.LLM_ROUTER_CHAIN)


class FallbackCloseTests(SimpleTestCase):
    @override_settings(
        GROQ_API_KEY="groq-key",
        GOOGLE_API_KEY="google-key",
        LLM_COOLDOWN_SECONDS=60,
        LLM_AUTH_COOLDOWN_SECONDS=600,
    )
    def test_aclose_closes_built_members_and_continues_after_a_failure(self):
        built = []

        class CloseRecordingClient(LLMClient):
            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.close_calls = 0
                built.append(self)

            async def ainvoke(self, messages):
                if self.model == "big":
                    raise SdkError(429, "rate limit")
                return AIMessage(content="flash answer")

            async def aclose(self):
                self.close_calls += 1
                if self.model == "big":
                    raise RuntimeError("close failed")

        llm.reset_cooldowns()
        self.addCleanup(llm.reset_cooldowns)
        with patch.dict(
            llm.PROVIDERS,
            {"groq": CloseRecordingClient, "gemini": CloseRecordingClient},
        ):
            client = FallbackLLMClient("groq:big,gemini:flash,groq:small")
            async_to_sync(client.ainvoke)("hi")
            members = {member.model: member for member in built}
            self.assertEqual(set(members), {"big", "flash"})

            with self.assertLogs("core.llm", level="WARNING") as logs:
                async_to_sync(client.aclose)()

        self.assertEqual(members["big"].close_calls, 1)
        self.assertEqual(members["flash"].close_calls, 1)
        self.assertIn("groq:big", "\n".join(logs.output))
        self.assertIn("close failed", "\n".join(logs.output))

    def test_aclose_does_not_build_members_that_were_never_used(self):
        built = []

        class NeverBuiltClient(LLMClient):
            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                built.append(self)

        with patch.dict(llm.PROVIDERS, {"groq": NeverBuiltClient}):
            async_to_sync(FallbackLLMClient("groq:big").aclose)()
        self.assertEqual(built, [])


class GeminiConfigTests(SimpleTestCase):
    def test_short_timeouts_are_raised_to_the_api_minimum(self):
        # Live API, Dec 2026: "Manually set deadline 3s is too short.
        # Minimum allowed deadline is 10s." (400 INVALID_ARGUMENT)
        with patch("google.genai.Client") as client_cls:
            llm.GeminiClient(model="gemini-2.5-flash", timeout=3)
            llm.GeminiClient(model="gemini-2.5-flash", timeout=30)
        timeouts = [
            call.kwargs["http_options"].timeout for call in client_cls.call_args_list
        ]
        self.assertEqual(timeouts, [10_000, 30_000])

    def test_every_google_client_uses_the_version_that_has_our_models(self):
        """v1, the SDK's default, has no gemini-flash-lite-latest (Dec 2026)."""
        with patch("google.genai.Client") as client_cls:
            llm.GeminiClient(model="gemini-flash-lite-latest", timeout=30)
            llm.GeminiClient(model="gemini-flash-lite-latest")
            GoogleGenAIEmbeddings(model="gemini-embedding-001", api_key="key")
        versions = [
            call.kwargs["http_options"].api_version
            for call in client_cls.call_args_list
        ]
        self.assertEqual(versions, ["v1beta"] * 3)

    def test_an_unreachable_provider_counts_as_unavailable(self):
        """Or it would be tried first again on every question."""
        nothing_listens = types.HttpOptions(base_url="http://127.0.0.1:9")
        client = open_client("key", nothing_listens)
        with self.assertRaises(Exception) as failure:
            client.models.generate_content(model="gemini-test", contents="hi")
        self.assertTrue(llm.is_unavailable_error(failure.exception))

    def test_json_mode_maps_to_response_mime_type(self):
        client = llm.GeminiClient(
            model="gemini-2.5-flash",
            max_tokens=512,
            model_kwargs={"response_format": {"type": "json_object"}},
        )
        _, config = client._convert_messages_to_contents_and_config("classify")
        self.assertEqual(config.response_mime_type, "application/json")
        # Thinking tokens count against max_output_tokens; never cap them.
        self.assertIsNone(config.max_output_tokens)


class CallSiteTests(SimpleTestCase):
    def test_answer_chain_puts_the_tier_model_first(self):
        from chat.services import rag_chain

        with patch.object(rag_chain, "get_vector_store", AsyncMock(return_value=None)):
            bot = async_to_sync(rag_chain.RagChatBot.create)(model_name="tier-model")
        self.assertEqual(bot.llm.chain[0], ("groq", "tier-model"))
        self.assertIn(("gemini", settings.GEMINI_MODEL), bot.llm.chain)

    def test_the_answering_model_does_nothing_else(self):
        """Groq's free plan gives each model 100 requests a day."""
        from chat.services import rag_chain

        with patch.object(rag_chain, "get_vector_store", AsyncMock(return_value=None)):
            bot = async_to_sync(rag_chain.RagChatBot.create)()
        answering = ("groq", settings.GROQ_MODEL)
        self.assertEqual(bot.llm.chain[0], answering)
        self.assertNotIn(answering, parse_chain(settings.LLM_ROUTER_CHAIN))
        # A question that can't be rewritten can't be answered: every model may try.
        self.assertNotEqual(bot.rephraser.chain[0], answering)
        self.assertCountEqual(bot.rephraser.chain, bot.llm.chain)

    def test_router_uses_its_short_chain_in_json_mode(self):
        from chat.services import llm_router

        client = llm_router._get_client()
        self.assertEqual(client.chain, parse_chain(settings.LLM_ROUTER_CHAIN))
        self.assertEqual(
            client.model_kwargs["response_format"], {"type": "json_object"}
        )

    def test_summaries_leave_the_models_that_answer_alone(self):
        from documents.services import summarizer

        chain = summarizer._get_summarizer_client().chain
        self.assertEqual(chain, parse_chain(settings.LLM_BACKGROUND_CHAIN))
        self.assertFalse(set(chain) & set(parse_chain(settings.LLM_CHAIN)[:3]))


class GroqConfigTests(SimpleTestCase):
    def test_sdk_retries_are_off_so_the_chain_can_fall_back_immediately(self):
        client = llm.GroqClient(model="openai/gpt-oss-120b")
        self.assertEqual(client._client.max_retries, 0)
        self.assertEqual(client._sync_client.max_retries, 0)


class ClientCloseTests(SimpleTestCase):
    @override_settings(GROQ_API_KEY="groq-key")
    def test_groq_client_closes_both_sdk_clients(self):
        with (
            patch("groq.AsyncGroq") as async_groq,
            patch("groq.Groq") as sync_groq,
        ):
            async_groq.return_value.close = AsyncMock()
            client = llm.GroqClient(model="openai/gpt-oss-120b")
            asyncio.run(client.aclose())
            asyncio.run(client.aclose())

        async_groq.assert_called_once_with(
            api_key="groq-key", timeout=None, max_retries=0
        )
        sync_groq.assert_called_once_with(
            api_key="groq-key", timeout=None, max_retries=0
        )
        self.assertEqual(async_groq.return_value.close.await_count, 2)
        self.assertEqual(sync_groq.return_value.close.call_count, 2)

    @override_settings(GOOGLE_API_KEY="google-key")
    def test_gemini_client_closes_the_async_sdk_client(self):
        with patch("google.genai.Client") as genai_client:
            genai_client.return_value.aio.aclose = AsyncMock()
            client = llm.GeminiClient(model="gemini-2.5-flash")
            asyncio.run(client.aclose())

        genai_client.assert_called_once()
        self.assertEqual(genai_client.call_args.kwargs["api_key"], "google-key")
        genai_client.return_value.aio.aclose.assert_awaited_once()

    @override_settings(GOOGLE_API_KEY="google-key")
    def test_gemini_client_does_not_create_an_async_side_to_close(self):
        sdk = SimpleNamespace()
        with patch("google.genai.Client", return_value=sdk):
            client = llm.GeminiClient(model="gemini-2.5-flash")
            asyncio.run(client.aclose())
        self.assertFalse(hasattr(sdk, "aio"))
