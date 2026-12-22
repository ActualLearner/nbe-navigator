"""The public library: which documents it lists, in what order, and how fresh it is."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, TypedDict

from django.db.models import Count, F, IntegerField, Max, Q, QuerySet, Value
from django.db.models.functions import (
    Coalesce,
    ExtractDay,
    ExtractMonth,
    ExtractYear,
)

from documents.models import Document, HarvestRun, Source

if TYPE_CHECKING:
    from django_stubs_ext import WithAnnotations

    class PublicationParts(TypedDict):
        pub_year: int | None
        pub_month: int
        pub_day: int

    DatedDocument = WithAnnotations[Document, PublicationParts]


class SourceStatus(TypedDict):
    slug: str
    name: str
    last_checked_at: datetime | None
    documents: int
    searchable: int


def library_documents() -> QuerySet[DatedDocument]:
    """Everything the library lists, with publication parts and without full text.

    HTML pages are chat-retrieval-only (D3, #70): never in the index, facets,
    stats or feed.
    """
    return _with_publication_parts(
        Document.objects.without_text()
        .exclude(doc_kind=Document.DocKind.HTML_PAGE)
        .select_related("source")
    )


def _with_publication_parts(
    queryset: QuerySet[Document],
) -> QuerySet[DatedDocument]:
    """Annotate the best-known publication year/month/day for sort/filter.

    Prefers the content-parsed publication_date; falls back to the WordPress
    upload-path year/month (day pinned to 1). Harvest date (created_at) is
    deliberately never mixed into publication logic.
    """
    return queryset.annotate(
        pub_year=Coalesce(
            ExtractYear("publication_date"),
            F("upload_year"),
            output_field=IntegerField(),
        ),
        pub_month=Coalesce(
            ExtractMonth("publication_date"),
            F("upload_month"),
            Value(1),
            output_field=IntegerField(),
        ),
        pub_day=Coalesce(
            ExtractDay("publication_date"), Value(1), output_field=IntegerField()
        ),
    )


def newest_published_first(
    queryset: QuerySet[DatedDocument],
) -> QuerySet[DatedDocument]:
    """Undated documents last. Most dates only name a month, so what the library
    found last comes first within it."""
    return queryset.order_by(
        F("pub_year").desc(nulls_last=True),
        F("pub_month").desc(nulls_last=True),
        F("pub_day").desc(nulls_last=True),
        "-created_at",
        "title",
    )


def source_statuses() -> list[SourceStatus]:
    """When each active source last answered, and how much of it is searchable."""
    checked = dict(
        # A run that found no listing did not see the source: it was down, or the
        # run only embedded or summarized.
        HarvestRun.objects.filter(discovered__gt=0, finished_at__isnull=False)
        .values_list("source_id")
        .annotate(Max("finished_at"))
    )
    in_library = ~Q(documents__doc_kind=Document.DocKind.HTML_PAGE)
    sources = (
        Source.objects.filter(active=True)
        .annotate(
            total=Count("documents", filter=in_library),
            searchable=Count(
                "documents", filter=in_library & Q(documents__embedded=True)
            ),
        )
        .order_by("slug")
    )
    return [
        {
            "slug": source.slug,
            "name": source.name,
            "last_checked_at": checked.get(source.pk),
            "documents": source.total,
            "searchable": source.searchable,
        }
        for source in sources
    ]
