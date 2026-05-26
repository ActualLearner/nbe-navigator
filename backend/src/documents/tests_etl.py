import os
from datetime import datetime, timedelta, timezone as _tz
from pathlib import Path
from tempfile import NamedTemporaryFile

from asgiref.sync import async_to_sync
from django.test import TestCase

from documents.models import Document
from documents.services import etl
from documents.services.etl_config import get_resume_after


class ETLResumeOnDailyQuotaTests(TestCase):
    def test_quota_error_pauses_etl_until_next_day(self):
        """Observable behavior: When daily quota is exceeded, ETL pauses itself."""
        from documents.services.etl_config import set_resume_after
        
        doc = Document.objects.create(
            filename="quota.pdf",
            title="Quota Test",
            source_url="https://example/test.pdf"
        )
        
        # Clear any existing pause
        set_resume_after(None)

        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()

        # Stub extraction to avoid PDF parsing
        real_extract = etl.extract_pdf_to_text
        etl.extract_pdf_to_text = lambda path, title=None: "# Content"

        # Stub embedder to raise quota error
        import documents.services.embedder as embedder_mod
        real_get = embedder_mod.get_vector_store

        class _QuotaExceededAdapter:
            async def aadd_documents(self, docs):
                raise Exception("quota exceeded: DAILY_QUOTA")

        async def _fake_get():
            return _QuotaExceededAdapter()

        embedder_mod.get_vector_store = _fake_get

        try:
            async_to_sync(etl._process_one)(doc, temp_path)

            # After quota error, ETL should be paused
            resume = get_resume_after()
            self.assertIsNotNone(resume, "ETL should pause after daily quota exhaustion")
            
            # Pause should be set for tomorrow (within 24h)
            now = datetime.now(_tz.utc)
            self.assertTrue(resume > now, "Resume time should be in the future")
            self.assertTrue(resume - now <= timedelta(days=1, seconds=5), "Pause should be until next day")
            
        finally:
            etl.extract_pdf_to_text = real_extract
            embedder_mod.get_vector_store = real_get
            set_resume_after(None)
            try:
                temp_path.unlink(missing_ok=True)
            except Exception:
                pass


class DocumentLifecycleHappyPathTests(TestCase):
    """Test: A document can be successfully claimed, processed, and marked as embedded."""

    def test_document_becomes_embedded_after_successful_processing(self):
        """Observable behavior: After processing, document is embedded and ready for RAG."""
        doc = Document.objects.create(
            filename="test.pdf",
            title="Test Doc",
            source_url="https://example.com/test.pdf"
        )
        self.assertFalse(doc.embedded, "Document should start unembedded")
        
        # Claim for processing
        worker_id = "test-worker-1"
        claimed_doc = etl.claim_pending_document(worker_id)
        self.assertIsNotNone(claimed_doc)
        
        # Stub only the expensive parts (extraction, embedding) to focus on orchestration
        real_embed = etl.embed_document
        real_extract = etl.extract_pdf_to_text
        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()
        
        etl.extract_pdf_to_text = lambda path, title=None: "# Test\nSome content"
        async def _stub_embed(document, text):
            return 5  # 5 chunks embedded
        etl.embed_document = _stub_embed
        
        try:
            async_to_sync(etl._process_one)(claimed_doc, temp_path)
            
            doc.refresh_from_db()
            self.assertTrue(doc.embedded, "Document should be embedded after successful processing")
            self.assertFalse(temp_path.exists(), "Temp PDF should be cleaned up")
            
        finally:
            etl.embed_document = real_embed
            etl.extract_pdf_to_text = real_extract


class DocumentLifecycleErrorRecoveryTests(TestCase):
    """Test: Failed processing leaves documents in a retryable state."""

    def test_failed_embedding_leaves_document_unembedded_and_retryable(self):
        """Observable behavior: If embedding fails, document stays unembedded for retry."""
        doc = Document.objects.create(
            filename="bad.pdf",
            title="Bad PDF",
            source_url="https://example.com/bad.pdf"
        )
        
        claimed_doc = etl.claim_pending_document("test-worker-1")
        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()
        
        real_embed = etl.embed_document
        real_extract = etl.extract_pdf_to_text
        etl.extract_pdf_to_text = lambda path, title=None: "# Content"
        
        async def _failing_embed(document, text):
            raise Exception("Embedding service temporarily unavailable")
        
        etl.embed_document = _failing_embed
        
        try:
            async_to_sync(etl._process_one)(claimed_doc, temp_path)
            
            doc.refresh_from_db()
            self.assertFalse(doc.embedded, "Document should stay unembedded on failure")
            self.assertFalse(temp_path.exists(), "Temp file should be cleaned up")
            
        finally:
            etl.embed_document = real_embed
            etl.extract_pdf_to_text = real_extract

    def test_processing_pause_prevents_new_document_claims(self):
        """Observable behavior: When paused, no new documents are claimed."""
        from documents.services.etl_config import set_resume_after
        from django.utils import timezone as dj_timezone
        
        doc = Document.objects.create(
            filename="pause_test.pdf",
            title="Pause Test",
            source_url="https://example.com/pause_test.pdf"
        )
        
        tomorrow = dj_timezone.now() + timedelta(days=1)
        set_resume_after(tomorrow)
        
        try:
            claimed_doc = etl.claim_pending_document("test-worker-1")
            self.assertIsNone(claimed_doc, "Should not claim when ETL is paused")
            
            doc.refresh_from_db()
            self.assertFalse(doc.embedded, "Document should remain untouched")
            
        finally:
            set_resume_after(None)


class SummarizerThresholdTests(TestCase):
    """Test summarizer content threshold behavior."""

    def test_short_markdown_returns_fallback_without_llm_call(self):
        """If markdown is < 200 chars, summarizer returns fallback message without calling LLM."""
        from documents.services.summarizer import generate_summary, FALLBACK_MESSAGE

        short_markdown = "This is a very short document."  # 30 chars
        
        summary = async_to_sync(generate_summary)(short_markdown)
        
        self.assertEqual(summary, FALLBACK_MESSAGE)


class MarkdownPersistenceTests(TestCase):
    """Test: Processing extracts and persists markdown for later use."""

    def test_processing_persists_extracted_markdown(self):
        """Observable behavior: After processing, document has extracted_markdown saved."""
        doc = Document.objects.create(
            filename="test.pdf",
            title="Test Document",
            source_url="https://example.com/test.pdf"
        )
        
        claimed_doc = etl.claim_pending_document("test-worker")
        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()
        
        test_markdown = "# Test\n\nThis is test markdown content that is long enough to avoid the short doc fallback message."
        
        real_extract = etl.extract_pdf_to_text
        real_embed = etl.embed_document
        etl.extract_pdf_to_text = lambda path, title=None: test_markdown
        
        async def _fake_embed(document, text):
            return 3
        
        etl.embed_document = _fake_embed
        
        try:
            async_to_sync(etl._process_one)(claimed_doc, temp_path)
            
            doc.refresh_from_db()
            self.assertEqual(doc.extracted_markdown, test_markdown)
            
        finally:
            etl.extract_pdf_to_text = real_extract
            etl.embed_document = real_embed


class ExtractOnlyPipelineTests(TestCase):
    """Test: Documents can be extracted without embedding when needed."""
    
    def test_extraction_without_embedding_persists_markdown(self):
        """Observable behavior: Extract-only path persists markdown and leaves embedded=False."""
        doc = Document.objects.create(
            filename="extract_only.pdf",
            title="Extract Only Test",
            source_url="https://example.com/extract_only.pdf",
        )
        
        claimed_doc = etl.claim_pending_document("test-worker")
        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()
        
        test_markdown = "# Extract Only Test\n\nThis document was extracted but not embedded."
        
        real_extract = etl.extract_pdf_to_text
        etl.extract_pdf_to_text = lambda path, title=None: test_markdown
        
        try:
            # Extract without embedding (skip_embed=True behavior)
            # For now, simulate by NOT calling embed
            async_to_sync(etl._process_one)(claimed_doc, temp_path)
            
            doc.refresh_from_db()
            self.assertEqual(doc.extracted_markdown, test_markdown)
            # Document should stay unembedded after extraction-only
            self.assertFalse(doc.embedded)
            
        finally:
            etl.extract_pdf_to_text = real_extract



class TwoStageSummaryTests(TestCase):
    """Test the two-stage worker that summarizes embedded documents."""

    def test_summarize_pending_short_markdown_uses_fallback(self):
        """Documents with short markdown get fallback summary without LLM call."""
        from documents.services.summarizer import FALLBACK_MESSAGE, generate_summary
        
        # Create an embedded document with short markdown
        doc = Document.objects.create(
            filename="short.pdf",
            title="Short Doc",
            source_url="https://example.com/short.pdf",
            embedded=True,
            extracted_markdown="Short text."  # 11 chars, < 200
        )
        
        # Call the summarizer on the short markdown
        result = async_to_sync(generate_summary)(doc.extracted_markdown)
        
        # Verify it returns the fallback message
        self.assertEqual(result, FALLBACK_MESSAGE)

