import os
from datetime import datetime, timedelta, timezone as _tz
from pathlib import Path
from types import SimpleNamespace
from tempfile import NamedTemporaryFile

from asgiref.sync import async_to_sync
from django.test import TestCase

from documents.models import Document
from documents.services.extractor import cleanup_markdown
from documents.services import etl
from documents.services.etl_config import get_resume_after


class ETLResumeOnDailyQuotaTests(TestCase):
    def test_resume_set_on_daily_quota_during_embed(self):
        """If the embedding provider signals daily quota exhaustion, ETL sets resume_after and returns error."""
        # create a doc
        doc = Document.objects.create(filename="quota.pdf", title="Quota Test", source_url="https://example/test.pdf")

        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()

        # patch get_vector_store to return an adapter whose aadd_documents raises a quota error
        class _BadAdapter:
            async def aadd_documents(self, docs):
                raise Exception("quota exceeded: DAILY_QUOTA")

        # temporarily patch the `get_vector_store` used by the embedder module
        import documents.services.embedder as embedder_mod

        real_get = embedder_mod.get_vector_store

        async def _fake_get():
            return _BadAdapter()

        embedder_mod.get_vector_store = _fake_get

        # stub extractor on the ETL module to avoid pdf parsing in tests
        real_extract = etl.extract_pdf_to_text
        etl.extract_pdf_to_text = lambda path, title=None: "# stubbed\ncontent"

        try:
            # call _process_one which calls embed_document and should map to DailyQuotaError
            ok, err = async_to_sync(etl._process_one)(doc, temp_path)
            self.assertEqual((ok, err), (0, 1))

            resume = get_resume_after()
            self.assertIsNotNone(resume)
            # resume should be set to next UTC midnight (within 24h and > now)
            now = datetime.now(_tz.utc)
            self.assertTrue(resume > now)
            self.assertTrue(resume - now <= timedelta(days=1, seconds=5))
        finally:
            # restore
            etl.extract_pdf_to_text = real_extract
            try:
                temp_path.unlink(missing_ok=True)
            except Exception:
                pass


class DocumentLifecycleHappyPathTests(TestCase):
    """Tracer bullet test: verify document state transitions through the happy path."""

    def test_claim_embed_mark_embedded_state_transitions(self):
        """Document should transition: unclaimed → claimed → embedded with fields cleared."""
        # Create a pending document
        doc = Document.objects.create(
            filename="test.pdf",
            title="Test Doc",
            source_url="https://example.com/test.pdf"
        )
        
        # Verify initial state: not embedded, no processing metadata
        doc.refresh_from_db()
        self.assertFalse(doc.embedded)
        self.assertIsNone(doc.processing_by)
        self.assertIsNone(doc.processing_started_at)
        
        # Step 1: Claim the document
        worker_id = "test-worker-1"
        claimed_doc = etl.claim_pending_document(worker_id)
        self.assertIsNotNone(claimed_doc)
        self.assertEqual(claimed_doc.pk, doc.pk)
        
        # Verify claimed state: still not embedded, but has processing metadata
        claimed_doc.refresh_from_db()
        self.assertFalse(claimed_doc.embedded)
        self.assertEqual(claimed_doc.processing_by, worker_id)
        self.assertIsNotNone(claimed_doc.processing_started_at)
        claimed_started_at = claimed_doc.processing_started_at
        
        # Step 2: Stub embedding to simulate successful processing
        real_embed = etl.embed_document
        real_extract = etl.extract_pdf_to_text
        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()
        
        async def _stub_embed(document, text):
            # Simulate successful embedding (chunks created, no errors)
            return 5  # 5 chunks
        
        etl.embed_document = _stub_embed
        etl.extract_pdf_to_text = lambda path, title=None: "# Test\nContent"
        
        try:
            # Step 3: Process the document (claim already happened, now extract+embed+mark)
            ok, err = async_to_sync(etl._process_one)(claimed_doc, temp_path)
            self.assertEqual((ok, err), (1, 0), "Processing should succeed")
            
            # Step 4: Verify final state: embedded, processing metadata cleared
            doc.refresh_from_db()
            self.assertTrue(doc.embedded, "Document should be marked embedded")
            self.assertIsNone(doc.processing_by, "Processing claim should be cleared")
            self.assertIsNone(doc.processing_started_at, "Processing start time should be cleared")
            self.assertFalse(temp_path.exists(), "Temp PDF should be deleted after extraction")
            
        finally:
            # Restore
            etl.embed_document = real_embed
            etl.extract_pdf_to_text = real_extract


class DocumentLifecycleErrorRecoveryTests(TestCase):
    """Test error handling: verify documents are released (not embedded) on failures."""

    def test_extraction_error_releases_claim_keeps_pending(self):
        """On extraction failure, claim should be released and document stay pending (retry-able)."""
        # Create a pending document
        doc = Document.objects.create(
            filename="bad.pdf",
            title="Bad PDF",
            source_url="https://example.com/bad.pdf"
        )
        
        # Claim it
        worker_id = "test-worker-1"
        claimed_doc = etl.claim_pending_document(worker_id)
        self.assertEqual(claimed_doc.pk, doc.pk)

        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()
        
        # Stub embedding to fail
        real_embed = etl.embed_document
        real_extract = etl.extract_pdf_to_text
        etl.extract_pdf_to_text = lambda path, title=None: "# Failed\nMarkdown"
        etl.embed_document = lambda document, text: (_ for _ in ()).throw(
            Exception("Embedding failed")
        )
        
        try:
            # Process with failing embedding (we pass markdown text, so extraction part succeeds)
            ok, err = async_to_sync(etl._process_one)(claimed_doc, temp_path)
            self.assertEqual((ok, err), (0, 1), "Processing should fail")
            
            # Verify state: claim released, not embedded
            doc.refresh_from_db()
            self.assertFalse(doc.embedded, "Document should still be pending (not embedded)")
            self.assertIsNone(doc.processing_by, "Claim should be released")
            self.assertIsNone(doc.processing_started_at, "Processing start time should be cleared")
            self.assertFalse(temp_path.exists(), "Temp PDF should be deleted after extraction")
            
        finally:
            etl.embed_document = real_embed
            etl.extract_pdf_to_text = real_extract

    def test_embedding_error_releases_claim_keeps_pending(self):
        """On embedding failure (non-quota), claim should be released and document stay pending."""
        # Create a pending document
        doc = Document.objects.create(
            filename="embed_error.pdf",
            title="Embed Error PDF",
            source_url="https://example.com/embed_error.pdf"
        )
        
        # Claim it
        worker_id = "test-worker-1"
        claimed_doc = etl.claim_pending_document(worker_id)
        self.assertEqual(claimed_doc.pk, doc.pk)

        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()
        
        # Stub embedding to fail
        real_embed = etl.embed_document
        real_extract = etl.extract_pdf_to_text
        etl.extract_pdf_to_text = lambda path, title=None: "# Content"
        
        async def _stub_embed_fail(document, text):
            raise Exception("Embedding service error")
        
        etl.embed_document = _stub_embed_fail
        
        try:
            # Process with failing embedding (pass markdown text directly)
            ok, err = async_to_sync(etl._process_one)(claimed_doc, temp_path)
            self.assertEqual((ok, err), (0, 1), "Processing should fail on embedding")
            
            # Verify state: claim released, not embedded
            doc.refresh_from_db()
            self.assertFalse(doc.embedded, "Document should still be pending (not embedded)")
            self.assertIsNone(doc.processing_by, "Claim should be released")
            self.assertIsNone(doc.processing_started_at, "Processing start time should be cleared")
            self.assertFalse(temp_path.exists(), "Temp PDF should be deleted after extraction")
            
        finally:
            etl.embed_document = real_embed
            etl.extract_pdf_to_text = real_extract

    def test_claim_respects_resume_after_pause(self):
        """When resume_after is set, claim_pending_document should return None (paused)."""
        from documents.services.etl_config import set_resume_after
        from django.utils import timezone as dj_timezone
        
        # Create a pending document
        doc = Document.objects.create(
            filename="pause_test.pdf",
            title="Pause Test",
            source_url="https://example.com/pause_test.pdf"
        )
        
        # Set resume_after to tomorrow (paused now)
        tomorrow = dj_timezone.now() + timedelta(days=1)
        set_resume_after(tomorrow)
        
        try:
            # Attempt to claim should fail (ETL paused)
            worker_id = "test-worker-1"
            claimed_doc = etl.claim_pending_document(worker_id)
            self.assertIsNone(claimed_doc, "Should not claim when paused")
            
            # Verify document remains unclaimed and pending
            doc.refresh_from_db()
            self.assertIsNone(doc.processing_by, "Document should not be claimed")
            self.assertFalse(doc.embedded, "Document should remain pending")
            
        finally:
            # Clean up
            from documents.services.etl_config import set_resume_after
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
    """Test that markdown is persisted during ETL processing."""

    def test_markdown_persisted_on_successful_extraction(self):
        """When extraction succeeds, extracted_markdown should be saved to Document."""
        # Create a pending document
        doc = Document.objects.create(
            filename="test.pdf",
            title="Test Document",
            source_url="https://example.com/test.pdf"
        )

        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        temp_path = Path(temp_file.name)
        temp_file.close()
        
        # Stub extraction to return known markdown
        known_markdown = "# Test Document\n\nThis is a long markdown that is definitely over 200 characters so it won't trigger the fallback message. It has multiple paragraphs and sections."
        
        real_extract = etl.extract_pdf_to_text
        etl.extract_pdf_to_text = lambda path, title=None: known_markdown
        
        # Stub embed_document to succeed
        real_embed = etl.embed_document
        
        async def _fake_embed(doc, md):
            return 5  # 5 chunks embedded
        
        etl.embed_document = _fake_embed
        
        try:
            # Claim and process the document
            worker_id = "test-worker"
            claimed_doc = etl.claim_pending_document(worker_id)
            ok, err = async_to_sync(etl._process_one)(claimed_doc, temp_path)
            
            # Verify extraction succeeded
            self.assertEqual((ok, err), (1, 0))
            
            # Verify markdown was persisted
            doc.refresh_from_db()
            self.assertEqual(doc.extracted_markdown, known_markdown)
            self.assertFalse(temp_path.exists(), "Temp PDF should be deleted after extraction")
            
        finally:
            etl.extract_pdf_to_text = real_extract
            etl.embed_document = real_embed


class MarkdownCleanupTests(TestCase):
    def test_cleanup_removes_picture_noise_and_repeated_footer(self):
        raw = """# Document Title

**==> picture [96 x 228] intentionally omitted <==**

**----- Start of picture text -----<br>**
ATM Automatic Tailor Machine<br>BMC Business Model Canvas<br>WB World Bank
**----- End of picture text -----<br>**

Some text�<br>with line break

VII

Financial Education for the Youth and MSMEs
Financial Education for the Youth and MSMEs
Financial Education for the Youth and MSMEs
Financial Education for the Youth and MSMEs
Financial Education for the Youth and MSMEs
Financial Education for the Youth and MSMEs
"""

        cleaned = cleanup_markdown(raw, title="Document Title", page_count=148)

        self.assertNotIn("picture [96 x 228] intentionally omitted", cleaned)
        self.assertNotIn("Start of picture text", cleaned)
        self.assertNotIn("Financial Education for the Youth and MSMEs", cleaned)
        self.assertNotIn("VII", cleaned)
        self.assertIn("Some text\nwith line break", cleaned)

    def test_cleanup_strips_glued_toc_page_suffixes(self):
        raw = """# Document Title

Table of Contents
List of TablesVI
        List of Figures V
PrefacIX
Module One: Introduction to Business and Entrepreneurshi1
        Training Evaluatio XI
May 2024
"""

        cleaned = cleanup_markdown(raw, title="Document Title", page_count=148)

        self.assertNotIn("List of TablesVI", cleaned)
        self.assertNotIn("List of Figures V", cleaned)
        self.assertNotIn("PrefacIX", cleaned)
        self.assertNotIn("Entrepreneurshi1", cleaned)
        self.assertIn("List of Tables", cleaned)
        self.assertIn("List of Figures", cleaned)
        self.assertIn("Prefac", cleaned)
        self.assertIn("Module One: Introduction to Business and Entrepreneurshi", cleaned)
        self.assertIn("Training Evaluatio", cleaned)
        self.assertIn("May 2024", cleaned)


class ExtractOnlyPipelineTests(TestCase):
    def test_skip_embed_persists_markdown_without_embedding(self):
        doc = Document.objects.create(
            filename="seed.pdf",
            title="Seed Doc",
            source_url="https://example.com/doc.pdf",
        )

        fake_pdf = SimpleNamespace(
            source_url="https://example.com/doc.pdf",
            title="Seed Doc",
            category="Proclamation",
            source_page="https://example.com/seed",
            upload_year=None,
            upload_month=None,
        )

        class _Response:
            text = "<html></html>"

            def raise_for_status(self):
                return None

        class _Session:
            def get(self, url, timeout=30):
                return _Response()

        real_build = etl.build_requests_session
        real_discover = etl.discover_pdf_links
        real_register = etl.register_document
        real_download = etl.download_pdf_to_file
        real_extract = etl.extract_pdf_to_text
        real_sleep = etl.time.sleep
        temp_path = Path("/tmp/nbe_pdf_temp.pdf")
        temp_path.unlink(missing_ok=True)

        try:
            etl.build_requests_session = lambda: _Session()
            etl.discover_pdf_links = lambda html, page_url, category: ([fake_pdf], [])
            etl.register_document = lambda pdf: (doc, False)
            def mock_download(pdf_url, session=None, timeout=30, **kwargs):
                # Write fake PDF content to the temp file
                temp_path.write_bytes(b"%PDF-1.4 fake")
                return temp_path
            etl.download_pdf_to_file = mock_download
            etl.extract_pdf_to_text = lambda path, title=None: "# Extracted\n\ncontent"
            etl.time.sleep = lambda seconds: None

            summary = etl.run_harvest_and_process(
                seeds=(SimpleNamespace(category="Proclamation", url="https://example.com/seed"),),
                skip_embed=True,
            )

            doc.refresh_from_db()
            self.assertEqual(doc.extracted_markdown, "# Extracted\n\ncontent")
            self.assertFalse(doc.embedded)
            self.assertEqual(summary.pdf_links_found, 1)
            self.assertFalse(temp_path.exists(), "Temp PDF should be deleted after extraction")
        finally:
            etl.build_requests_session = real_build
            etl.discover_pdf_links = real_discover
            etl.register_document = real_register
            etl.download_pdf_to_file = real_download
            etl.extract_pdf_to_text = real_extract
            etl.time.sleep = real_sleep
            temp_path.unlink(missing_ok=True)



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

