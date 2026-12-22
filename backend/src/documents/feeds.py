"""RSS feed of the newest documents, served to readers as SITE_URL/feed.xml."""

import re
from datetime import datetime

from django.conf import settings
from django.contrib.syndication.views import Feed

from documents.models import Document
from documents.services.library import library_documents, newest_published_first

# XML 1.0 cannot carry these, and text extracted from PDFs sometimes does.
_NOT_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


class NewestDocumentsFeed(Feed):
    title = "Birr AI: new official documents"
    description = (
        "The newest publications of the National Bank of Ethiopia, the Ministry of "
        "Revenue, the Ethiopian Capital Market Authority and the Ethiopian "
        "Securities Exchange."
    )
    language = "en"

    def link(self) -> str:
        return f"{settings.SITE_URL}/new"

    def feed_url(self) -> str:
        return f"{settings.SITE_URL}/feed.xml"

    def items(self):
        return newest_published_first(library_documents())[:50]

    def item_title(self, item: Document) -> str:
        return _NOT_XML.sub("", item.title or item.filename or "Untitled document")

    def item_description(self, item: Document) -> str:
        origin = ", ".join(filter(None, [item.source.name, item.category]))
        summary = (item.summary or "").strip()
        return _NOT_XML.sub("", f"{origin}. {summary}".strip())

    def item_link(self, item: Document) -> str:
        return f"{settings.SITE_URL}/documents/{item.pk}"

    def item_pubdate(self, item: Document) -> datetime:
        """When the library found it: publication dates often only name a month."""
        return item.created_at
