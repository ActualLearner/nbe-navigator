"""Quota classification, pacing, and the daily embedding budget (#256)."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync, sync_to_async
from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from google.genai.errors import ClientError

from documents.models import Document, EmbeddingUsage
from documents.services import etl
from documents.services.embedder import (
    EmbedPass,
    _embed_batch,
    embed_document,
    pacific_today,
    quota_scope,
    retry_delay_seconds,
)
from documents.services.errors import (
    DailyQuotaError,
    EmbeddingDeferred,
    EmbeddingTooLarge,
)
from documents.tests.factories import create_document, source

PRODUCTION_TEXT = (
    "You exceeded your current quota, please check your plan and billing details. "
    "For more information on this error, head to: "
    "https://aistudio.google.com/docs/rate-limits. To monitor your current usage, "
    "head to: https://aistudio.google.com/rate-limit. \n"
    "* Quota exceeded for metric: "
    "generativelanguage.googleapis.com/embed_content_free_tier_requests, limit: 100, "
    "model: gemini-embedding-1.0, description: Embed content requests per minute "
    "limit exceeded on Free Tier. See "
    "https://aistudio.google.com/docs/rate-limits.\n"
    "Please retry in 44.578900142s."
)

PER_MINUTE_JSON = {
    "error": {
        "code": 429,
        "status": "RESOURCE_EXHAUSTED",
        "message": PRODUCTION_TEXT,
        "details": [
            {
                "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                "violations": [
                    {
                        "quotaMetric": (
                            "generativelanguage.googleapis.com/"
                            "embed_content_free_tier_requests"
                        ),
                        "quotaId": (
                            "EmbedContentRequestsPerMinutePerProjectPerModel-FreeTier"
                        ),
                        "quotaDimensions": {
                            "location": "global",
                            "model": "gemini-embedding-1.0",
                        },
                        "quotaValue": "100",
                    }
                ],
            },
            {
                "@type": "type.googleapis.com/google.rpc.RetryInfo",
                "retryDelay": "44s",
            },
        ],
    }
}

PER_DAY_JSON = {
    "error": {
        "code": 429,
        "status": "RESOURCE_EXHAUSTED",
        "message": (
            "Quota exceeded for metric: "
            "generativelanguage.googleapis.com/embed_content_free_tier_requests, "
            "limit: 1000, model: gemini-embedding-1.0, description: Embed content "
            "requests per day limit exceeded on Free Tier."
        ),
        "details": [
            {
                "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                "violations": [
                    {
                        "quotaMetric": (
                            "generativelanguage.googleapis.com/"
                            "embed_content_free_tier_requests"
                        ),
                        "quotaId": (
                            "EmbedContentRequestsPerDayPerProjectPerModel-FreeTier"
                        ),
                        "quotaDimensions": {
                            "location": "global",
                            "model": "gemini-embedding-1.0",
                        },
                        "quotaValue": "1000",
                    }
                ],
            }
        ],
    }
}


class _FakeClock:
    def __init__(self, start: float = 0.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class QuotaClassificationTests(TestCase):
    def test_production_text_is_per_minute_with_delay(self):
        exc = Exception(PRODUCTION_TEXT)

        self.assertEqual(quota_scope(exc), "minute")
        self.assertAlmostEqual(retry_delay_seconds(exc), 44.578900142)

    def test_client_error_reads_the_encoded_details_payload(self):
        exc = ClientError(429, PER_MINUTE_JSON)

        self.assertEqual(quota_scope(exc), "minute")
        # google-genai serializes the full payload into str(exc), so the prose
        # retry hint wins over the coarser RetryInfo `retryDelay: 44s`.
        self.assertAlmostEqual(retry_delay_seconds(exc), 44.578900142)

    def test_per_day_variants_are_daily(self):
        text_exc = Exception(
            "Quota exceeded: requests per day limit exceeded on Free Tier"
        )
        client_exc = ClientError(429, PER_DAY_JSON)

        self.assertEqual(quota_scope(text_exc), "day")
        self.assertEqual(quota_scope(client_exc), "day")

    def test_non_rate_limit_and_windowless_rate_limit(self):
        self.assertIsNone(quota_scope(ValueError("boom")))
        self.assertEqual(
            quota_scope(ClientError(429, {"error": {"code": 429}})), "other"
        )


class EmbedBatchQuotaTests(TestCase):
    def _batch(self):
        return [object()]

    def test_per_day_error_raises_daily_quota_without_sleeping(self):
        adapter = AsyncMock()
        adapter.aadd_documents.side_effect = ClientError(429, PER_DAY_JSON)
        with patch(
            "documents.services.embedder.asyncio.sleep", new=AsyncMock()
        ) as mock_sleep:
            with self.assertRaises(DailyQuotaError):
                async_to_sync(_embed_batch)(
                    self._batch(),
                    vector_store=adapter,
                    document_name="doc.pdf",
                    max_retries=4,
                )

        mock_sleep.assert_not_awaited()

    def test_per_minute_retries_then_reraises_client_error(self):
        adapter = AsyncMock()
        adapter.aadd_documents.side_effect = ClientError(429, PER_MINUTE_JSON)
        with patch(
            "documents.services.embedder.asyncio.sleep", new=AsyncMock()
        ) as mock_sleep:
            with self.assertRaises(ClientError):
                async_to_sync(_embed_batch)(
                    self._batch(),
                    vector_store=adapter,
                    document_name="doc.pdf",
                    max_retries=3,
                )

        self.assertEqual(adapter.aadd_documents.await_count, 3)
        self.assertEqual(mock_sleep.await_count, 2)


class EmbedPassPacingTests(TestCase):
    def test_pace_uses_next_slot_and_first_call_never_sleeps(self):
        clock = _FakeClock()
        sleep = AsyncMock(side_effect=clock.advance)
        embed_pass = EmbedPass(
            chunks_per_minute=60,
            daily_budget=800,
            deadline=1000.0,
            clock=clock,
            sleep=sleep,
        )

        async_to_sync(embed_pass.pace)(10)
        self.assertEqual(sleep.await_count, 0)

        async_to_sync(embed_pass.pace)(20)
        self.assertEqual(sleep.await_count, 1)
        self.assertAlmostEqual(sleep.await_args.args[0], 10.0)

        clock.advance(25.0)
        async_to_sync(embed_pass.pace)(10)
        self.assertEqual(sleep.await_count, 1)

    def test_from_settings_uses_the_configured_deadline_offset(self):
        with override_settings(
            EMBED_CHUNKS_PER_MINUTE=50,
            EMBED_DAILY_CHUNK_BUDGET=700,
            EMBED_PASS_SECONDS=300,
        ):
            before = time.monotonic()
            embed_pass = EmbedPass.from_settings()
            after = time.monotonic()

        self.assertEqual(embed_pass.chunks_per_minute, 50)
        self.assertEqual(embed_pass.daily_budget, 700)
        self.assertGreaterEqual(embed_pass.deadline, before + 300)
        self.assertLessEqual(embed_pass.deadline, after + 300)


class EmbedDocumentBudgetTests(TestCase):
    def setUp(self):
        self.today = pacific_today()
        self.adapter = AsyncMock()

    def test_budget_deferral_skips_delete_and_keeps_document_unembedded(self):
        EmbeddingUsage.objects.create(day=self.today, chunks=790)
        doc = create_document(
            filename="big.pdf",
            source_url="https://example.com/big.pdf",
            embedded=False,
        )
        embed_pass = EmbedPass(
            chunks_per_minute=60,
            daily_budget=800,
            deadline=float("inf"),
            sleep=AsyncMock(),
        )

        with self.assertRaises(EmbeddingDeferred):
            async_to_sync(embed_document)(
                doc,
                "\n\n".join(
                    f"Paragraph {i} " + ("banking policy " * 80) for i in range(120)
                ),
                adapter=self.adapter,
                embed_pass=embed_pass,
            )

        self.adapter.adelete_by_source_url.assert_not_awaited()
        doc.refresh_from_db()
        self.assertFalse(doc.embedded)

    def test_too_large_raises_before_delete(self):
        doc = create_document(
            filename="huge.pdf",
            source_url="https://example.com/huge.pdf",
            embedded=False,
        )
        embed_pass = EmbedPass(
            chunks_per_minute=60,
            daily_budget=1,
            deadline=float("inf"),
            sleep=AsyncMock(),
        )

        with self.assertRaises(EmbeddingTooLarge):
            async_to_sync(embed_document)(
                doc,
                "\n\n".join(
                    f"Paragraph {i} " + ("banking policy " * 80) for i in range(120)
                ),
                adapter=self.adapter,
                embed_pass=embed_pass,
            )

        self.adapter.adelete_by_source_url.assert_not_awaited()

    def test_successful_batches_record_chunks_for_today(self):
        doc = create_document(
            filename="usage.pdf",
            source_url="https://example.com/usage.pdf",
            embedded=False,
        )
        embed_pass = EmbedPass(
            chunks_per_minute=60,
            daily_budget=800,
            deadline=float("inf"),
            sleep=AsyncMock(),
        )
        markdown = "\n\n".join(
            f"Directive paragraph {i} " + ("banking policy " * 80) for i in range(120)
        )

        written = async_to_sync(embed_document)(
            doc, markdown, adapter=self.adapter, embed_pass=embed_pass
        )

        self.assertGreater(written, 20)
        usage = EmbeddingUsage.objects.get(day=self.today)
        self.assertEqual(usage.chunks, written)


class EmbedPendingQuotaTests(TransactionTestCase):
    def setUp(self):
        self.today = pacific_today()

    def tearDown(self):
        # asyncio.run() runs sync_to_async() ORM calls in asgiref's shared
        # thread-sensitive worker thread, which opens its own DB connection.
        # Close it from that same thread so test DB teardown can proceed.
        asyncio.run(sync_to_async(connections.close_all)())

    def _doc(self, name: str, embedded: bool = False):
        return create_document(
            filename=name,
            source_url=f"https://example.com/{name}",
            embedded=embedded,
            extracted_markdown="# content",
        )

    def test_newest_deferred_older_small_embedded(self):
        old = self._doc("old.pdf")
        new = create_document(
            filename="new.pdf",
            source_url="https://example.com/new.pdf",
            embedded=False,
            extracted_markdown="\n\n".join(
                f"Paragraph {i} " + ("banking policy " * 80) for i in range(120)
            ),
        )
        Document.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(days=2)
        )
        EmbeddingUsage.objects.create(day=self.today, chunks=790)
        adapter = AsyncMock()

        with patch(
            "documents.services.embedder.get_vector_store",
            AsyncMock(return_value=adapter),
        ):
            ok, err = etl.embed_pending_documents()

        self.assertEqual((ok, err), (1, 0))
        old.refresh_from_db()
        new.refresh_from_db()
        self.assertTrue(old.embedded)
        self.assertFalse(new.embedded)
        self.assertEqual(EmbeddingUsage.objects.get(day=self.today).chunks, 791)

    def test_rules_in_force_then_new_then_the_shortest_are_embedded_first(self):
        backlog = timezone.now() - timedelta(days=30)
        for name, category, length, created_at in (
            ("report.pdf", "Annual Report", 50, backlog),
            ("long rule.pdf", "Directives", 900, backlog),
            ("replaced rule.pdf", "Directives", 50, backlog),
            ("short rule.pdf", "Directives", 100, backlog),
            ("proclamation.pdf", "Income Tax Proclamation", 2000, backlog),
            ("new long rule.pdf", "Directives", 900, timezone.now()),
        ):
            document = self._doc(name)
            Document.objects.filter(pk=document.pk).update(
                category=category,
                extracted_markdown="x" * length,
                created_at=created_at,
            )
        Document.objects.filter(filename="replaced rule.pdf").update(
            reference="SBB/84/2022"
        )
        Document.objects.filter(filename="long rule.pdf").update(
            reference="SBB/97/2025", repeals=["SBB/84/2022"]
        )
        order = []

        async def _fake_embed(document, markdown_text, **kwargs):
            order.append(document.filename)
            return 1

        with patch.object(etl, "embed_document", side_effect=_fake_embed):
            ok, err = etl.embed_pending_documents()

        self.assertEqual((ok, err), (6, 0))
        self.assertEqual(
            order,
            [
                "new long rule.pdf",
                "short rule.pdf",
                "proclamation.pdf",
                "long rule.pdf",
                "replaced rule.pdf",
                "report.pdf",
            ],
        )

    def _run(self, **kwargs):
        adapter = AsyncMock()
        with patch(
            "documents.services.embedder.get_vector_store",
            AsyncMock(return_value=adapter),
        ):
            result = etl.embed_pending_documents(**kwargs)
        return result, [
            (len(batch.args[0]), batch.kwargs["per_vector"])
            for batch in adapter.aadd_documents.await_args_list
        ]

    def _long(self, name: str, paragraphs: int, **fields):
        return create_document(
            filename=name,
            source_url=f"https://example.com/{name}",
            extracted_markdown="\n\n".join(
                f"Article {i} " + ("banking policy " * 60) for i in range(paragraphs)
            ),
            **fields,
        )

    @override_settings(EMBED_DAILY_CHUNK_BUDGET=20, EMBED_CHUNKS_PER_MINUTE=10**9)
    def test_passages_share_vectors_when_the_backlog_exceeds_the_day(self):
        doc = self._long("long law.pdf", 40)

        result, batches = self._run()

        self.assertEqual((result, batches), ((1, 0), [(20, 4), (20, 4)]))
        doc.refresh_from_db()
        self.assertEqual((doc.embedded, doc.rough_vectors), (True, True))
        self.assertEqual(EmbeddingUsage.objects.get(day=self.today).chunks, 10)

    @override_settings(EMBED_DAILY_CHUNK_BUDGET=50, EMBED_CHUNKS_PER_MINUTE=10**9)
    def test_rough_documents_are_redone_once_nothing_waits(self):
        rough = self._long("rough.pdf", 20, embedded=True, rough_vectors=True)
        self._long("too long to redo.pdf", 60, embedded=True, rough_vectors=True)
        new = self._long("new.pdf", 10)

        result, batches = self._run()

        self.assertEqual((result, batches), ((2, 0), [(10, 1), (20, 1)]))
        rough.refresh_from_db()
        new.refresh_from_db()
        self.assertFalse(rough.rough_vectors or new.rough_vectors)

    @override_settings(EMBED_DAILY_CHUNK_BUDGET=50, EMBED_CHUNKS_PER_MINUTE=10**9)
    def test_rough_documents_wait_for_the_other_sources(self):
        self._long("rough.pdf", 20, embedded=True, rough_vectors=True)
        self._long("new.pdf", 10, source=source("mor"))

        result, batches = self._run(source=source("nbe"))

        self.assertEqual((result, batches), ((0, 0), []))

    def test_a_document_without_english_leaves_the_queue(self):
        doc = self._doc("amharic.pdf")
        Document.objects.filter(pk=doc.pk).update(extracted_markdown="ታክስ ከፋይ " * 9)

        result, batches = self._run()

        self.assertEqual((result, batches), ((0, 0), []))
        doc.refresh_from_db()
        self.assertEqual((doc.embedded, doc.english_extracted), (False, False))

    def test_budget_already_spent_never_calls_embed_document(self):
        self._doc("spent.pdf")
        EmbeddingUsage.objects.create(day=self.today, chunks=800)
        with patch.object(etl, "embed_document") as mock_embed:
            ok, err = etl.embed_pending_documents()

        self.assertEqual((ok, err), (0, 0))
        mock_embed.assert_not_called()

    def test_deadline_in_past_embeds_nothing(self):
        self._doc("late.pdf")
        with patch.object(etl, "embed_document") as mock_embed:
            ok, err = etl.embed_pending_documents(deadline=0.0)

        self.assertEqual((ok, err), (0, 0))
        mock_embed.assert_not_called()

    def test_daily_quota_error_stops_after_first_document(self):
        self._doc("first.pdf")
        self._doc("second.pdf")
        embedded = AsyncMock(side_effect=DailyQuotaError("daily limit"))
        with patch.object(etl, "embed_document", embedded):
            ok, err = etl.embed_pending_documents()

        self.assertEqual((ok, err), (0, 0))
        self.assertEqual(embedded.await_count, 1)


class EmbedBatchRegressionTests(TestCase):
    """The pre-fix embedder treated the production per-minute 429 as a daily
    quota and raised DailyQuotaError instead of waiting and retrying."""

    def test_per_minute_client_error_retries_after_retry_delay(self):
        adapter = AsyncMock()
        adapter.aadd_documents.side_effect = [ClientError(429, PER_MINUTE_JSON), None]
        with patch(
            "documents.services.embedder.asyncio.sleep", new=AsyncMock()
        ) as mock_sleep:
            async_to_sync(_embed_batch)(
                [object()],
                vector_store=adapter,
                document_name="doc.pdf",
                max_retries=4,
            )

        mock_sleep.assert_awaited_once()
        self.assertAlmostEqual(mock_sleep.await_args.args[0], 45.578900142)
        self.assertEqual(adapter.aadd_documents.await_count, 2)


class PacificTodayTests(TestCase):
    def test_pacific_today_uses_los_angeles_midnight(self):
        self.assertEqual(
            pacific_today(datetime(2026, 12, 21, 7, 30, tzinfo=UTC)),
            datetime(2026, 12, 20).date(),
        )
        self.assertEqual(
            pacific_today(datetime(2026, 12, 21, 9, 0, tzinfo=UTC)),
            datetime(2026, 12, 21).date(),
        )
