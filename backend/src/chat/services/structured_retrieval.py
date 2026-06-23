"""Structured (metadata) retrieval for the chat orchestrator.

Everything here is a plain Django ORM query against ``Document``. This is the
deliberately non-LLM half of the chat system: counts, availability checks, and
document lists are answered with ``COUNT(*)`` and ``filter(...)``, not by asking
a model to guess. The orchestrator stacks the result of this alongside semantic
retrieval and hands both to a single generation step.

Filtering uses the **publication date** (``upload_year`` / ``upload_month``,
parsed from the NBE upload path) rather than ``created_at`` (our discovery
date), because collection questions like "released last month" mean *published*,
per PRD §5.3. The document index (``documents/views.py``) filters its "recent"
facet on discovery date; that distinction is intentional and documented.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field

from django.db.models import Q
from documents.models import Document

from .question_signals import DateWindow, QuestionSignals

# How many documents to surface in the prompt block / API list. Keeps the LLM
# context bounded; the total count is always exact regardless of this cap.
MAX_LISTED_DOCUMENTS = 10


@dataclass(frozen=True, slots=True)
class MatchedDocument:
    id: int
    title: str
    category: str
    publication_label: str
    source_url: str


@dataclass(frozen=True, slots=True)
class StructuredContext:
    total_count: int = 0
    matched_documents: tuple[MatchedDocument, ...] = field(default_factory=tuple)
    window_label: str | None = None
    categories: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_empty(self) -> bool:
        return self.total_count == 0

    def source_urls(self) -> list[str]:
        seen: set[str] = set()
        urls: list[str] = []
        for doc in self.matched_documents:
            if doc.source_url and doc.source_url not in seen:
                seen.add(doc.source_url)
                urls.append(doc.source_url)
        return urls

    def as_prompt_block(self) -> str:
        """Render a compact, factual block for the generation prompt."""
        scope_parts: list[str] = []
        if self.categories:
            scope_parts.append("category " + ", ".join(self.categories))
        if self.window_label:
            scope_parts.append(self.window_label)
        scope = (" matching " + " / ".join(scope_parts)) if scope_parts else ""

        lines = [
            "STRUCTURED DOCUMENT FACTS (from the document database — these "
            "counts and dates are exact):",
            f"- Total matching documents{scope}: {self.total_count}",
        ]
        if self.matched_documents:
            shown = len(self.matched_documents)
            lines.append(
                f"- Showing {shown} of {self.total_count} " f"(most recent first):"
            )
            for doc in self.matched_documents:
                date_part = (
                    f" — {doc.publication_label}" if doc.publication_label else ""
                )
                cat_part = f" [{doc.category}]" if doc.category else ""
                lines.append(f"  * {doc.title}{cat_part}{date_part} ({doc.source_url})")
        elif self.total_count == 0:
            lines.append("- No documents in the collection match this request.")
        return "\n".join(lines)


def _publication_label(year: int | None, month: int | None) -> str:
    if not year:
        return ""
    if month and 1 <= month <= 12:
        return f"{calendar.month_name[month]} {year}"
    return str(year)


def _filter_by_window(queryset, window: DateWindow):
    after_start = Q(upload_year__gt=window.start_year) | Q(
        upload_year=window.start_year, upload_month__gte=window.start_month
    )
    before_end = Q(upload_year__lt=window.end_year) | Q(
        upload_year=window.end_year, upload_month__lte=window.end_month
    )
    return queryset.filter(after_start & before_end).filter(upload_year__isnull=False)


def build_structured_context(signals: QuestionSignals) -> StructuredContext:
    """Run the metadata queries implied by ``signals``. Synchronous ORM."""
    queryset = Document.objects.all()

    if signals.categories:
        queryset = queryset.filter(category__in=list(signals.categories))
    if signals.date_window is not None:
        queryset = _filter_by_window(queryset, signals.date_window)

    total_count = queryset.count()

    ordered = queryset.order_by("-upload_year", "-upload_month", "title")[
        :MAX_LISTED_DOCUMENTS
    ]

    matched = tuple(
        MatchedDocument(
            id=doc.pk,
            title=doc.title or doc.filename,
            category=doc.category,
            publication_label=_publication_label(doc.upload_year, doc.upload_month),
            source_url=doc.source_url,
        )
        for doc in ordered
    )

    return StructuredContext(
        total_count=total_count,
        matched_documents=matched,
        window_label=signals.date_window.label if signals.date_window else None,
        categories=signals.categories,
    )
