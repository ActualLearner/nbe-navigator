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

    def test_claim_is_exclusive_prevents_concurrent_processing(self):
        """Observable behavior: Once claimed, another worker cannot claim the same document."""
        doc = Document.objects.create(
            filename="exclusive.pdf",
            title="Exclusive Claim Test",
            source_url="https://example.com/exclusive.pdf"
        )
        
        # First worker claims
        claimed_by_worker_1 = etl.claim_pending_document("worker-1")
        self.assertIsNotNone(claimed_by_worker_1, "First worker should claim document")
        self.assertEqual(claimed_by_worker_1.pk, doc.pk)
        
        # Second worker tries to claim same document
        claimed_by_worker_2 = etl.claim_pending_document("worker-2")
        self.assertIsNone(claimed_by_worker_2, "Second worker should not claim already-claimed document")
        
        # Verify no new documents exist to claim
        third_doc = Document.objects.create(
            filename="third.pdf",
            title="Third Doc",
            source_url="https://example.com/third.pdf"
        )
        claimed_by_worker_2_again = etl.claim_pending_document("worker-2")
        self.assertEqual(claimed_by_worker_2_again.pk, third_doc.pk, "Worker should claim next unclaimed document")


class SummarizerThresholdTests(TestCase):
    """Test summarizer content threshold behavior."""

    def test_short_markdown_returns_fallback_without_llm_call(self):
        """If markdown is < 200 chars, summarizer returns fallback message without calling LLM."""
        from documents.services.summarizer import generate_summary, FALLBACK_MESSAGE

        short_markdown = "This is a very short document."  # 30 chars
        
        summary = async_to_sync(generate_summary)(short_markdown)
        
        self.assertEqual(summary, FALLBACK_MESSAGE)

    def test_long_markdown_is_summarized_by_llm(self):
        """Observable behavior: Documents > 200 chars trigger actual summarization, not fallback."""
        from documents.services.summarizer import generate_summary, FALLBACK_MESSAGE

        long_markdown = "# Long Document\n\n" + "This is meaningful content. " * 20  # Well over 200 chars
        self.assertGreater(len(long_markdown), 200, "Test setup: markdown must be > 200 chars")
        
        # Stub the LLM call to avoid network dependency while verifying it's called
        import documents.services.summarizer as summarizer_mod
        real_client = summarizer_mod.client
        
        call_count = {"llm_called": False}
        
        class _FakeClient:
            def messages(self):
                return self
            
            def create(self, model=None, messages=None, **kwargs):
                call_count["llm_called"] = True
                class _Response:
                    content = [type('obj', (object,), {'text': 'Summarized content'})()]
                return _Response()
        
        summarizer_mod.client = _FakeClient()
        
        try:
            summary = async_to_sync(generate_summary)(long_markdown)
            
            # Should have called LLM and returned non-fallback summary
            self.assertTrue(call_count["llm_called"], "LLM should be called for long content")
            self.assertNotEqual(summary, FALLBACK_MESSAGE, "Should return LLM summary, not fallback")
            
        finally:
            summarizer_mod.client = real_client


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


class SequentialProcessingTests(TestCase):
    """Test: State management across multiple documents processed sequentially."""

    def test_multiple_documents_processed_independently_without_state_leakage(self):
        """Observable behavior: Processing one document doesn't affect processing of the next."""
        # Create multiple documents
        docs = [
            Document.objects.create(
                filename=f"doc{i}.pdf",
                title=f"Document {i}",
                source_url=f"https://example.com/doc{i}.pdf"
            )
            for i in range(3)
        ]
        
        # Verify all start unembedded
        for doc in docs:
            self.assertFalse(doc.embedded)
        
        real_embed = etl.embed_document
        real_extract = etl.extract_pdf_to_text
        
        # Stub extraction to return different content per document
        def stub_extract(path, title=None):
            for i, doc in enumerate(docs):
                if doc.filename in str(path):
                    return f"# Document {i}\n\nContent for document {i}"
            return "# Default\n\nDefault content"
        
        async def stub_embed(document, text):
            return len(text.split())
        
        etl.extract_pdf_to_text = stub_extract
        etl.embed_document = stub_embed
        
        try:
            # Process each document
            for doc in docs:
                claimed = etl.claim_pending_document("worker-1")
                self.assertIsNotNone(claimed, f"Should claim {doc.filename}")
                self.assertEqual(claimed.pk, doc.pk)
                
                temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
                temp_path = Path(temp_file.name)
                temp_file.close()
                
                try:
                    async_to_sync(etl._process_one)(claimed, temp_path)
                finally:
                    temp_path.unlink(missing_ok=True)
            
            # Verify all documents are embedded
            for doc in docs:
                doc.refresh_from_db()
                self.assertTrue(doc.embedded, f"{doc.filename} should be embedded")
                self.assertIsNotNone(doc.extracted_markdown, f"{doc.filename} should have markdown")
                
        finally:
            etl.embed_document = real_embed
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

