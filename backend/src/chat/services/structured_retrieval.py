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
from collections.abc import Iterable
from dataclasses import dataclass, field

from django.contrib.postgres.search import SearchQuery, SearchVector
from django.db.models import Func, Q, QuerySet, Value
from django.db.models.functions import Concat

from documents.models import Document
from documents.services.library import newest_published_first, with_publication_parts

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

    def as_card(self) -> dict:
        """What the chat shows for this document."""
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "publication_date": self.publication_label,
            "source_url": self.source_url,
        }


@dataclass(frozen=True, slots=True)
class StructuredContext:
    total_count: int = 0
    matched_documents: tuple[MatchedDocument, ...] = field(default_factory=tuple)
    window_label: str | None = None
    categories: tuple[str, ...] = field(default_factory=tuple)
    # Set when documents were narrowed by what they are about.
    subject: str | None = None
    # How many there were before a subject that matched none of them.
    total_without_subject: int | None = None
    temporal_selection: str | None = None
    # Every matching document, not only the listed ones: what to search in.
    scope_urls: tuple[str, ...] = ()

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

    def _scope(self) -> str:
        """' in Directives (2024)': the category and date part of the filter."""
        text = " in " + " or ".join(self.categories) if self.categories else ""
        return text + (f" ({self.window_label})" if self.window_label else "")

    def _headline(self) -> str:
        """One exact sentence on how many documents match."""
        total, scope = self.total_count, self._scope()
        if self.is_empty:
            if not self.subject:
                return f"No documents{scope} are in the collection."
            text = f"No documents{scope} mention “{self.subject}” in their title or summary."
            if self.total_without_subject:
                text += (
                    f" The collection has {self.total_without_subject}{scope} in all."
                )
            return text
        shown = len(self.matched_documents)
        if self.temporal_selection in ("latest", "earliest") and shown == 1:
            which = "most recent" if self.temporal_selection == "latest" else "earliest"
            about = f" on “{self.subject}”" if self.subject else ""
            return f"The {which} document{scope}{about}:"
        documents = f"{total} document{'' if total == 1 else 's'}{scope}"
        if self.subject:
            verb, its = ("mentions", "its") if total == 1 else ("mention", "their")
            documents += f" that {verb} “{self.subject}” in {its} title or summary"
        if shown < total:
            return f"The collection has {documents}. The {shown} most recent:"
        return f"The collection has {documents}:"

    def as_prompt_block(self) -> str:
        """Render a compact, factual block for the generation prompt."""
        lines = [
            "STRUCTURED DOCUMENT FACTS (from the document database — these "
            "counts and dates are exact):",
            self._headline(),
        ]
        for doc in self.matched_documents:
            date_part = f" — {doc.publication_label}" if doc.publication_label else ""
            cat_part = f" [{doc.category}]" if doc.category else ""
            lines.append(
                f"  * {doc.title}{cat_part}{date_part} "
                f"(document id {doc.id}; {doc.source_url})"
            )
        return "\n".join(lines)

    def as_answer(self) -> str:
        """The facts as an answer. The chat lists the documents below it."""
        return self._headline()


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
    in_window = combined & Q(upload_year__isnull=False)
    return queryset.filter(in_window | _names_fiscal_year(windows))


def _names_fiscal_year(windows: tuple[DateWindow, ...]) -> Q:
    """Titles with a fiscal year: "Annual Report 2023-2024" came out in 2025."""
    named = Q(pk__in=[])
    for window in windows:
        first, last = window.start_year, window.end_year
        if last == first + 1:
            years = rf"{first}\s*[-/–]\s*({last}|{last % 100:02d})([^0-9]|$)"
            named |= Q(title__regex=years)
    return named


def _matched_documents(docs) -> tuple[MatchedDocument, ...]:
    return tuple(
        MatchedDocument(
            id=doc.pk,
            title=doc.title or doc.filename,
            category=doc.category,
            publication_label=(
                f"{doc.publication_date:%B %Y}"
                if doc.publication_date
                else _publication_label(doc.upload_year, doc.upload_month)
            ),
            source_url=doc.source_url,
        )
        for doc in docs
    )


def document_cards(ids: Iterable[int]) -> dict[int, dict]:
    """Cards by document id, for answers that are opened again later."""
    documents = Document.objects.without_text().filter(id__in=set(ids))
    return {doc.id: doc.as_card() for doc in _matched_documents(documents)}


def _about(
    queryset: QuerySet[Document], subject: str, *, names_only: bool = False
) -> QuerySet[Document]:
    """Documents that are called, or whose summary mentions, ``subject``."""
    if re.search(r"\.\w+$", subject):
        # A literal filename needs an exact match: "March.pdf" does not
        # establish the existence of "OtherMarch.pdf" (or vice versa).
        return queryset.filter(Q(title__iexact=subject) | Q(filename__iexact=subject))
    names = ("title", "filename")
    # Word forms: "requirement" finds "requirements".
    words = SearchVector(*names, *([] if names_only else ["summary"]), config="english")
    matches = Q(words=SearchQuery(subject, config="english"))
    # Names by letters and digits alone: "SBB/90/2024" finds "SBB-90-2024".
    squeezed = re.sub(r"[\W_]+", "", subject)
    if squeezed:
        matches |= Q(names_squeezed__icontains=squeezed)
    return queryset.alias(
        words=words,
        names_squeezed=Func(
            Concat(*(Concat(name, Value("\n")) for name in names)),
            Value(r"[ [:punct:]]"),
            Value(""),
            Value("g"),
            function="regexp_replace",
        ),
    ).filter(matches)


def _about_subject(
    queryset: QuerySet[Document], plan: QueryPlan
) -> QuerySet[Document] | None:
    """Narrow to the plan's subject; None when it does not tell documents apart."""
    subject = plan.subject or ""
    if not plan.temporal_selection:
        return _about(queryset, subject)
    # "The latest X" is one document, so look for one that is called X. In "what
    # does the latest annual report say about inflation?" none is: the subject
    # is inside the report.
    named = _about(queryset, subject, names_only=plan.temporal_selection != "top_n")
    return None if plan.topic_text and not named.exists() else named


def build_structured_context(plan: QueryPlan) -> StructuredContext:
    """Run the metadata queries implied by the plan. Synchronous ORM."""
    queryset = Document.objects.publications().without_text()

    if plan.explicit_document_ids:
        # The user explicitly selected these documents (issue #41). Explicit
        # selection wins: scope to exactly those ids and skip category/date/
        # title narrowing, which could otherwise exclude the chosen documents
        # (e.g. "summarize this directive" on a document categorised as a
        # Regulation).
        queryset = queryset.filter(id__in=list(plan.explicit_document_ids))
        total_count = queryset.count()
        matched = _matched_documents(
            queryset.order_by("-upload_year", "-upload_month", "title", "id")[
                :MAX_LISTED_DOCUMENTS
            ]
        )
        return StructuredContext(
            total_count=total_count,
            matched_documents=matched,
            scope_urls=tuple(doc.source_url for doc in matched),
        )

    if plan.categories:
        queryset = queryset.filter(category__in=list(plan.categories))
    if plan.date_windows:
        queryset = _filter_by_windows(queryset, plan.date_windows)

    subject, total_without_subject = plan.subject, None
    if subject:
        about = _about_subject(queryset, plan)
        if about is None:
            subject = None
        else:
            if not about.exists():
                total_without_subject = queryset.count()
            queryset = about
    elif plan.topic_text:
        exact_match = Document.objects.publications().filter(
            Q(title__iexact=plan.topic_text) | Q(filename__iexact=plan.topic_text)
        )
        if exact_match.exists():
            queryset = queryset.filter(id__in=exact_match.values("id"))

    total_count = queryset.count()

    ordered = newest_published_first(with_publication_parts(queryset))
    if plan.temporal_selection == "earliest":
        ordered = ordered.order_by("pub_year", "pub_month", "pub_day", "title", "id")
    if plan.temporal_selection in ("latest", "earliest"):
        ordered = ordered.filter(pub_year__isnull=False)

    limit = MAX_LISTED_DOCUMENTS
    if plan.intent == "comparison":
        limit = 2
    elif plan.temporal_selection in ("latest", "earliest"):
        limit = 1
    elif plan.temporal_selection == "top_n":
        limit = 5

    matched = _matched_documents(ordered[:limit])
    if plan.temporal_selection:
        scope_urls = tuple(doc.source_url for doc in matched)
    else:
        scope_urls = tuple(queryset.order_by().values_list("source_url", flat=True))

    return StructuredContext(
        total_count=total_count,
        matched_documents=matched,
        window_label=(
            ", ".join(w.label for w in plan.date_windows) if plan.date_windows else None
        ),
        categories=plan.categories,
        subject=subject,
        total_without_subject=total_without_subject,
        temporal_selection=plan.temporal_selection,
        scope_urls=scope_urls,
    )
