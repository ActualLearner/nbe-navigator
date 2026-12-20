"""D21 LLM-formatted responses: the <<documents:...>> tag pipeline.

The answer LLM may place a ``<<documents:id1,id2>>`` marker on its own line
where a document-list UI belongs. The pipeline strips every marker from the
displayed/persisted text, parses the ids, drops unknown ones, and caps them
at 20. No marker may ever reach the user.
"""

from django.test import TestCase, TransactionTestCase

from chat.services.rag_chain import RagChatBot, extract_document_tags
from core.document import Chunk as LCDocument
from core.llm import FakeLLMClient
from documents.tests.factories import create_document, seed_sources

from .helpers import drain as _drain


class ExtractDocumentTagsTests(TestCase):
    def test_parses_ids_and_strips_marker(self):
        text = "Before.\n<<documents:3,7>>\nAfter."
        clean, ids = extract_document_tags(text, {3, 7})
        self.assertEqual(ids, (3, 7))
        self.assertNotIn("<<documents:", clean)
        self.assertIn("Before.", clean)
        self.assertIn("After.", clean)

    def test_strips_all_occurrences(self):
        text = "A <<documents:1>> B <<documents:2>> C"
        clean, ids = extract_document_tags(text, {1, 2})
        self.assertEqual(clean, "A  B  C")
        self.assertEqual(ids, (1, 2))

    def test_drops_unknown_ids(self):
        clean, ids = extract_document_tags("x\n<<documents:1,999>>", {1})
        self.assertEqual(ids, (1,))
        self.assertNotIn("<<documents:", clean)

    def test_skips_malformed_non_integer_ids(self):
        clean, ids = extract_document_tags("x\n<<documents:1,abc,2,?!>>", {1, 2})
        self.assertEqual(ids, (1, 2))
        self.assertNotIn("<<documents:", clean)

    def test_caps_at_twenty_ids(self):
        valid = set(range(100))
        joined = ",".join(str(i) for i in range(50))
        _, ids = extract_document_tags(f"<<documents:{joined}>>", valid)
        self.assertEqual(len(ids), 20)

    def test_no_marker_yields_unchanged_text(self):
        clean, ids = extract_document_tags("plain answer", {1})
        self.assertEqual(clean, "plain answer")
        self.assertEqual(ids, ())


class TagPipelineIntegrationTests(TransactionTestCase):
    """stream_answer surfaces parsed tag ids on the result and done event."""

    @staticmethod
    def _make_doc(url: str, text: str = "chunk") -> LCDocument:
        return LCDocument(page_content=text, metadata={"source_url": url})

    def _run(self, question: str, reply_template: str):
        seed_sources()
        # Compute the real "last month" so the fixture matches whatever
        # date.today() resolves when stream_answer calls build_plan.
        from datetime import date as _date

        today = _date.today()
        if today.month == 1:
            last_year, last_month = today.year - 1, 12
        else:
            last_year, last_month = today.year, today.month - 1
        doc = create_document(
            filename="tagged.pdf",
            title="Tagged Directive",
            category="Directives",
            source_url="https://nbe.gov.et/files/tagged.pdf",
            upload_year=last_year,
            upload_month=last_month,
        )
        llm = FakeLLMClient(responses=[reply_template.format(doc_id=doc.id)])
        adapter_docs = [self._make_doc("https://nbe.gov.et/files/tagged.pdf")]
        from .test_orchestrator import FakeVectorAdapter

        bot = RagChatBot(FakeVectorAdapter(adapter_docs), llm)
        events = list(_drain(bot.stream_answer(question, history=[])))
        return doc, events[-1]

    def test_tag_pipeline_happy_path(self):
        doc, done = self._run(
            "What do the directives from last month require?",
            "They require licensing.\n<<documents:{doc_id},99999>>",
        )
        self.assertTrue(done["done"])
        self.assertEqual(done["document_tag_ids"], [doc.id])
        result = done["result"]
        self.assertEqual(result.document_tag_ids, (doc.id,))
        self.assertNotIn("<<documents:", result.answer)
        self.assertIn("They require licensing.", result.answer)

    def test_no_tag_keeps_current_behavior(self):
        doc, done = self._run(
            "What do the directives from last month require?",
            "They require licensing.",
        )
        self.assertTrue(done["done"])
        self.assertEqual(done.get("document_tag_ids"), [])
        self.assertEqual(done["result"].document_tag_ids, ())
