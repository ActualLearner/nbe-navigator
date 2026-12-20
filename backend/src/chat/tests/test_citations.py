"""Citation extraction handles html_page (non-PDF) URLs (#70)."""

from types import SimpleNamespace

from django.test import SimpleTestCase

from chat.services.rag_chain import RagChatBot


class CollectSourceUrlsTests(SimpleTestCase):
    def test_collects_unique_urls_in_order(self):
        docs = [
            SimpleNamespace(
                page_content="text",
                metadata={
                    "source_url": "https://nbe.gov.et/about-us/our-history/",
                    "doc_kind": "html_page",
                },
            ),
            SimpleNamespace(
                page_content="more",
                metadata={
                    "source_url": "https://nbe.gov.et/files/directive.pdf",
                    "doc_kind": "file",
                },
            ),
            # Duplicate URL is deduped.
            SimpleNamespace(
                page_content="again",
                metadata={"source_url": "https://nbe.gov.et/files/directive.pdf"},
            ),
        ]

        urls = RagChatBot._collect_source_urls(docs)

        self.assertEqual(
            urls,
            [
                "https://nbe.gov.et/about-us/our-history/",
                "https://nbe.gov.et/files/directive.pdf",
            ],
        )

    def test_non_pdf_url_passes_through_unmodified(self):
        docs = [
            SimpleNamespace(
                page_content="text",
                metadata={"source_url": "https://nbe.gov.et/contact/"},
            )
        ]

        urls = RagChatBot._collect_source_urls(docs)

        self.assertEqual(urls, ["https://nbe.gov.et/contact/"])
