"""Structured (metadata) retrieval for the chat orchestrator.

Everything here is a plain Django ORM query against ``Document``. This is the
deliberately non-LLM half of the chat system: counts, availability checks, and
document lists are answered with ``COUNT(*)`` and ``filter(...)``, not by asking
a model to guess. The orchestrator stacks the result of this alongside semantic
retrievers and hands both to a single generation step.

Filtering uses the **publication date** (``upload_year`` / ``upload_month``,
parsed from the NBE upload path) rather than ``created_at`` (our discovery
date), because collection questions like "released last month" mean *published*,
per PRD §5.3. The document index (``documents/views.py``) filters its "recent"
facet on discovery date; that distinction is intentional and documented.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field

from django.db.models import Q

from documents.models import Document

from .question_signals import DateWindow, QueryPlan

# How many documents to surface in the prompt block / API list. Keeps the LLM
# context bounded; the total count is always exact regardless of this cap.
# D21 raised it from 10 to 20: with LLM-formatted answers the matched
# documents are passed to the model as data (and surfaced through the
# document-tag UI), so a wider window is useful.
MAX_LISTED_DOCUMENTS = 20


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

    def _fact_lines(self) -> list[str]:
        """The factual lines, without any prompt header."""
        scope_parts: list[str] = []
        if self.categories:
            scope_parts.append("category " + ", ".join(self.categories))
        if self.window_label:
            scope_parts.append(self.window_label)
        scope = (" matching " + " / ".join(scope_parts)) if scope_parts else ""

        lines = [f"- Total matching documents{scope}: {self.total_count}"]
        if self.matched_documents:
            shown = len(self.matched_documents)
            lines.append(
                f"- Showing {shown} of {self.total_count} (most recent first):"
            )
            for doc in self.matched_documents:
                date_part = (
                    f" — {doc.publication_label}" if doc.publication_label else ""
                )
                cat_part = f" [{doc.category}]" if doc.category else ""
                lines.append(
                    f"  * {doc.title}{cat_part}{date_part} "
                    f"(document id {doc.id}; {doc.source_url})"
                )
        elif self.total_count == 0:
            lines.append("- No documents in the collection match this request.")
        return lines

    def as_prompt_block(self) -> str:
        """Render a compact, factual block for the generation prompt."""
        header = (
            "STRUCTURED DOCUMENT FACTS (from the document database — these "
            "counts and dates are exact):"
        )
        return "\n".join([header] + self._fact_lines())

    def as_answer_block(self) -> str:
        """Render the facts as a user-facing answer (no prompt header).

        The typed hand-off between retrieval and answering: callers never
        strip headers off the prompt block with string surgery.
        """
        return "\n".join(self._fact_lines()).strip()


def _publication_label(year: int | None, month: int | None) -> str:
    if not year:
        return ""
    if month and 1 <= month <= 12:
        return f"{calendar.month_name[month]} {year}"
    return str(year)


def _filter_by_window(queryset, window: DateWindow):
    return queryset.filter(_window_q(window)).filter(upload_year__isnull=False)


def _window_q(window: DateWindow) -> Q:
    after_start = Q(upload_year__gt=window.start_year) | Q(
        upload_year=window.start_year, upload_month__gte=window.start_month
    )
    before_end = Q(upload_year__lt=window.end_year) | Q(
        upload_year=window.end_year, upload_month__lte=window.end_month
    )
    return after_start & before_end


def _filter_by_windows(queryset, windows: tuple[DateWindow, ...]):
    """Union of all plan windows (D21): "Feb or April 2026" matches either."""
    combined = Q()
    for window in windows:
        combined |= _window_q(window)
    return queryset.filter(combined).filter(upload_year__isnull=False)


def _matched_documents(docs) -> tuple[MatchedDocument, ...]:
    return tuple(
        MatchedDocument(
            id=doc.pk,
            title=doc.title or doc.filename,
            category=doc.category,
            publication_label=_publication_label(doc.upload_year, doc.upload_month),
            source_url=doc.source_url,
        )
        for doc in docs
    )


def build_structured_context(plan: QueryPlan) -> StructuredContext:
    """Run the metadata queries implied by the plan. Synchronous ORM."""
    queryset = Document.objects.without_text()

    if plan.explicit_document_ids:
        # The user explicitly selected these documents (issue #41). Explicit
        # selection wins: scope to exactly those ids and skip category/date/
        # title narrowing, which could otherwise exclude the chosen documents
        # (e.g. "summarize this directive" on a document categorised as a
        # Regulation).
        queryset = queryset.filter(id__in=list(plan.explicit_document_ids))
        total_count = queryset.count()
        ordered = queryset.order_by("-upload_year", "-upload_month", "title", "id")[
            :MAX_LISTED_DOCUMENTS
        ]
        return StructuredContext(
            total_count=total_count,
            matched_documents=_matched_documents(ordered),
            window_label=None,
            categories=(),
        )

    if plan.categories:
        queryset = queryset.filter(category__in=list(plan.categories))
    if plan.date_windows:
        queryset = _filter_by_windows(queryset, plan.date_windows)

    if (
        plan.topic_text
        and plan.intent == "list"
        and not plan.categories
        and not plan.date_windows
    ):
        # Topic discovery: semantic handles it.
        pass

    if plan.availability_topic:
        # Availability must not treat every document in a category as proof
        # that a specifically requested subject exists.
        # A literal filename also needs an exact match: "March.pdf" does not
        # establish the existence of "OtherMarch.pdf" (or vice versa).
        lookup = (
            "iexact" if re.search(r"\.\w+$", plan.availability_topic) else "icontains"
        )
        matching_topic = Document.objects.filter(
            Q(**{f"title__{lookup}": plan.availability_topic})
            | Q(**{f"filename__{lookup}": plan.availability_topic})
        )
        if matching_topic.exists():
            queryset = queryset.filter(id__in=matching_topic.values("id"))
        else:
            queryset = queryset.none()
    elif plan.topic_text:
        exact_match = Document.objects.filter(
            Q(title__iexact=plan.topic_text) | Q(filename__iexact=plan.topic_text)
        )
        if exact_match.exists():
            queryset = queryset.filter(id__in=exact_match.values("id"))

    total_count = queryset.count()

    sort_base = ["-upload_year", "-upload_month", "title", "id"]
    if plan.temporal_selection == "earliest":
        sort_base = ["upload_year", "upload_month", "title", "id"]
        # Explicit handling of missing metadata: exclude them
        queryset = queryset.filter(upload_year__isnull=False)
    elif plan.temporal_selection == "latest":
        queryset = queryset.filter(upload_year__isnull=False)

    limit = MAX_LISTED_DOCUMENTS
    if plan.intent == "comparison":
        limit = 2
    elif plan.temporal_selection in ("latest", "earliest"):
        limit = 1
    elif plan.temporal_selection == "top_n":
        limit = 2

    ordered = queryset.order_by(*sort_base)[:limit]

    return StructuredContext(
        total_count=total_count,
        matched_documents=_matched_documents(ordered),
        window_label=(
            ", ".join(w.label for w in plan.date_windows) if plan.date_windows else None
        ),
        categories=plan.categories,
    )
