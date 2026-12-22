from __future__ import annotations

import logging
from datetime import timedelta

from django.db.models import Count, F, Max, Min, Q
from django.utils import timezone
from django.utils.cache import patch_cache_control
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Document, SavedDocument, Source
from .serializers import (
    DocumentDetailSerializer,
    DocumentSerializer,
    DocumentTextSerializer,
    SourceSerializer,
)
from .services.law_status import LawBook
from .services.library import (
    library_documents,
    newest_published_first,
    source_statuses,
)
from .services.library_search import best_match_first, search_documents

logger = logging.getLogger(__name__)

ALLOWED_FILE_TYPES = {
    "pdf",
    "doc",
    "docx",
    "xls",
    "xlsx",
    "csv",
    "zip",
    "html",
    "other",
}


class DocumentPagination(PageNumberPagination):
    page_size = 24
    page_size_query_param = "page_size"
    max_page_size = 48
    page_query_param = "page"

    def summary(self) -> dict:
        """Totals and links for the page ``paginate_queryset`` just produced."""
        assert self.page is not None
        return {
            "count": self.page.paginator.count,
            "total_pages": self.page.paginator.num_pages,
            "next": self.get_next_link(),
            "previous": self.get_previous_link(),
        }


class SourceListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        queryset = (
            Source.objects.filter(active=True)
            .annotate(document_count=Count("documents"))
            .order_by("slug")
        )
        return Response(SourceSerializer(queryset, many=True).data)


class LibraryStatusView(APIView):
    """How fresh the library is and how much of it can be searched (#267)."""

    permission_classes = [AllowAny]

    def get(self, request):
        sources = source_statuses()
        checks = [s["last_checked_at"] for s in sources if s["last_checked_at"]]
        response = Response(
            {
                "last_checked_at": max(checks, default=None),
                "documents": sum(s["documents"] for s in sources),
                "searchable": sum(s["searchable"] for s in sources),
                "sources": sources,
            }
        )
        patch_cache_control(response, public=True, max_age=60)
        return response


class SourceCategoryGroupsView(APIView):
    """Categories grouped by source for the filter UI (#76, D14).

    Returns one group per Source that has indexable documents, each with its
    category counts over the whole public index (html_page documents are
    chat-retrieval-only and never appear here, D3/#70). The frontend narrows
    the groups to the selected sources; the index endpoint's flat category
    facets keep doing per-filter narrowing.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        rows = (
            Document.objects.publications()
            .exclude(category="")
            .exclude(category__isnull=True)
            .values("source__slug", "source__name", "category")
            .annotate(total=Count("id"))
            .order_by("source__slug", "category")
        )
        groups: dict[tuple[str, str], list[dict]] = {}
        for row in rows:
            key = (row["source__slug"], row["source__name"])
            groups.setdefault(key, []).append(
                {"name": row["category"], "count": row["total"]}
            )
        return Response(
            [
                {"slug": slug, "name": name, "categories": categories}
                for (slug, name), categories in sorted(groups.items())
            ]
        )


def _parse_bool(value: str, name: str) -> bool | None:
    normalized = (value or "").strip().lower()
    if not normalized:
        return None
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise ValidationError({name: "Use true or false."})


def _parse_year(value: str, name: str) -> int | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        year = int(value)
    except ValueError as exc:
        raise ValidationError({name: "Use a four-digit year."}) from exc
    if year < 1900 or year > timezone.now().year + 1:
        raise ValidationError({name: "Use a realistic publication year."})
    return year


def _apply_file_type_filter(queryset, file_type: str):
    if file_type == "other":
        known = Q()
        for extension in ALLOWED_FILE_TYPES - {"other"}:
            known |= Q(filename__iendswith=f".{extension}") | Q(
                source_url__iendswith=f".{extension}"
            )
        return queryset.exclude(known)
    return queryset.filter(
        Q(filename__iendswith=f".{file_type}")
        | Q(source_url__iendswith=f".{file_type}")
    )


def _apply_recent_filter(queryset, recent: str):
    if not recent:
        return queryset
    today = timezone.now().date()
    ranges = {
        "week": today - timedelta(days=7),
        "month": today - timedelta(days=31),
        "quarter": today - timedelta(days=92),
    }
    if recent not in ranges:
        raise ValidationError({"recent": "Use week, month, or quarter."})
    cutoff = ranges[recent]
    # Tuple comparison (year, month, day) >= cutoff, spelled out for the ORM.
    return queryset.filter(
        Q(pub_year__gt=cutoff.year)
        | Q(pub_year=cutoff.year, pub_month__gt=cutoff.month)
        | Q(
            pub_year=cutoff.year,
            pub_month=cutoff.month,
            pub_day__gte=cutoff.day,
        )
    )


def _saved_lookup_for(user, documents) -> dict[int, object]:
    if not getattr(user, "is_authenticated", False):
        return {}
    document_ids = [document.pk for document in documents]
    if not document_ids:
        return {}
    return dict(
        SavedDocument.objects.filter(
            user=user, document_id__in=document_ids
        ).values_list("document_id", "created_at")
    )


def _serializer_context(request, documents) -> dict:
    return {
        "request": request,
        "saved_document_lookup": _saved_lookup_for(request.user, documents),
        "law_book": LawBook.load(),
    }


def _stats_for(queryset) -> dict:
    """All facet counts in one aggregate query instead of four COUNT(*)s."""
    aggregated = queryset.aggregate(
        with_summary=Count("pk", filter=~Q(summary="") & Q(summary__isnull=False)),
        with_extracted_text=Count(
            "pk",
            filter=~Q(extracted_markdown="") & Q(extracted_markdown__isnull=False),
        ),
        ai_indexed=Count("pk", filter=Q(embedded=True)),
        pending_ai_index=Count("pk", filter=Q(embedded=False)),
    )
    return aggregated


class DocumentIndexView(APIView):
    # Public read: the document corpus is shared, indexable content. Anonymous
    # requests resolve to AnonymousUser (auth returns None for no token) and
    # _saved_lookup_for() returns {} for them, so saved_by_current_user=false.
    permission_classes = [AllowAny]

    def get(self, request):  # noqa: C901  # baseline 2026-12; split when next changed
        query = (request.query_params.get("q") or "").strip()
        category = (request.query_params.get("category") or "").strip()
        sort = (request.query_params.get("sort") or "").strip()
        if not sort:
            sort = "relevance" if query else "-created_at"
        embedded_filter = _parse_bool(
            request.query_params.get("embedded", ""), "embedded"
        )
        has_summary = _parse_bool(
            request.query_params.get("has_summary", ""), "has_summary"
        )
        saved = _parse_bool(request.query_params.get("saved", ""), "saved")
        year_from = _parse_year(request.query_params.get("year_from", ""), "year_from")
        year_to = _parse_year(request.query_params.get("year_to", ""), "year_to")
        file_type = (
            (
                request.query_params.get("file_type")
                or request.query_params.get("document_type")
                or ""
            )
            .strip()
            .lower()
        )
        recent = (request.query_params.get("recent") or "").strip().lower()
        # One source ("nbe") or several ("nbe,esx") — the UI multi-selects.
        source_param = (request.query_params.get("source") or "").strip().lower()
        source_slugs = [
            part.strip() for part in source_param.split(",") if part.strip()
        ]

        if year_from and year_to and year_from > year_to:
            raise ValidationError({"year_to": "To year must be after from year."})

        if file_type and file_type not in ALLOWED_FILE_TYPES:
            raise ValidationError(
                {
                    "file_type": (
                        "Use pdf, doc, docx, xls, xlsx, csv, zip, html, or other."
                    )
                }
            )

        # The detail endpoint 404s for what the library leaves out.
        queryset = library_documents()

        if query:
            queryset = search_documents(queryset, query)

        if embedded_filter is True:
            queryset = queryset.filter(embedded=True)
        elif embedded_filter is False:
            queryset = queryset.filter(embedded=False)

        if has_summary is True:
            queryset = queryset.exclude(summary="").exclude(summary__isnull=True)
        elif has_summary is False:
            queryset = queryset.filter(Q(summary="") | Q(summary__isnull=True))

        if saved is not None and not request.user.is_authenticated:
            # This endpoint is public; the saved facet only makes sense for a
            # signed-in user. Reject rather than 500 on AnonymousUser.
            raise ValidationError({"saved": "Sign in to filter by saved documents."})
        if saved is True:
            queryset = queryset.filter(saved_by__user=request.user)
        elif saved is False:
            queryset = queryset.exclude(saved_by__user=request.user)

        if year_from:
            queryset = queryset.filter(pub_year__gte=year_from)
        if year_to:
            queryset = queryset.filter(pub_year__lte=year_to)
        if file_type:
            queryset = _apply_file_type_filter(queryset, file_type)
        queryset = _apply_recent_filter(queryset, recent)

        # Faceted-search convention (#source filter): the sources facet is
        # computed from every other active filter EXCEPT the source selection,
        # so its counts stay stable while users switch sources. The source
        # filter itself applies before category facets, so choosing a source
        # narrows the category list (dependent-filter behavior).
        source_facet_queryset = queryset

        if source_slugs:
            # Fail closed: unknown slugs simply contribute no documents.
            queryset = queryset.filter(source__slug__in=source_slugs)

        category_options_queryset = queryset
        if category:
            # Comma-separated values enable multi-select category facets in the
            # UI ("Directives,Public Notice"); a single value keeps working.
            selected_categories = [
                part.strip() for part in category.split(",") if part.strip()
            ]
            if selected_categories:
                queryset = queryset.filter(category__in=selected_categories)

        allowed_sorts = {
            "relevance",
            "created_at",
            "-created_at",
            "upload_year",
            "-upload_year",
            "title",
            "-title",
            "category",
            "-category",
            "filename",
            "-filename",
        }
        if sort not in allowed_sorts:
            raise ValidationError({"sort": "Use a supported sort value."})

        if sort == "relevance" and not query:
            sort = "-upload_year"

        # Ranking reads each match's search vector, so only the page query does it.
        ranked = best_match_first(queryset, query) if sort == "relevance" else None
        if ranked is not None:
            queryset = queryset.order_by()
        elif sort in {"upload_year", "-upload_year"}:
            # "Newest/oldest published" — prefer real publication dates, fall
            # back to upload-path year/month; undated documents sort last.
            if sort.startswith("-"):
                queryset = newest_published_first(queryset)
            else:
                queryset = queryset.order_by(
                    F("pub_year").asc(nulls_last=True),
                    F("pub_month").asc(nulls_last=True),
                    F("pub_day").asc(nulls_last=True),
                    "title",
                    "-created_at",
                )
        elif sort in {"title", "category", "filename"}:
            queryset = queryset.order_by(sort, "-created_at")
        elif sort in {"-title", "-category", "-filename"}:
            queryset = queryset.order_by(sort, "-created_at")
        else:
            queryset = queryset.order_by(sort)

        queryset = queryset.distinct()
        category_options_queryset = category_options_queryset.distinct()

        categories = sorted(
            set(
                category_options_queryset.exclude(category="")
                .exclude(category__isnull=True)
                .values_list("category", flat=True)
            )
        )

        # Per-category counts against the *other* active filters, so facet
        # checkboxes can show "Directives · 207" and dim zero-count options.
        category_counts = {
            row["category"]: row["total"]
            for row in category_options_queryset.exclude(category="")
            .exclude(category__isnull=True)
            .values("category")
            .annotate(total=Count("id"))
        }

        year_stats = queryset.aggregate(
            min_year=Min("pub_year"),
            max_year=Max("pub_year"),
        )

        source_counts = (
            source_facet_queryset.values("source__slug", "source__name")
            .annotate(total=Count("id", distinct=True))
            .order_by("source__slug")
        )
        sources = [
            {
                "slug": row["source__slug"],
                "name": row["source__name"],
                "count": row["total"],
            }
            for row in source_counts
        ]

        # One pass over filenames/URLs instead of an EXISTS probe per type.
        known_types = sorted(ALLOWED_FILE_TYPES - {"other"})
        present: set[str] = set()
        for filename, source_url in category_options_queryset.values_list(
            "filename", "source_url"
        ):
            for candidate in known_types:
                if candidate in present:
                    continue
                suffix = f".{candidate}"
                if (filename or "").lower().endswith(suffix) or (
                    source_url or ""
                ).lower().endswith(suffix):
                    present.add(candidate)
            if len(present) == len(known_types):
                break
        file_types = [t for t in known_types if t in present]

        paginator = DocumentPagination()
        paginated_queryset: list[Document] = (
            paginator.paginate_queryset(queryset if ranked is None else ranked, request)
            or []
        )
        context = _serializer_context(request, paginated_queryset)
        serialized = DocumentSerializer(
            paginated_queryset, many=True, context=context
        ).data

        document_stats = _stats_for(queryset)

        return Response(
            {
                **paginator.summary(),
                "categories": categories,
                "category_counts": category_counts,
                "sources": sources,
                "file_types": file_types,
                "year_range": {
                    "min": year_stats.get("min_year"),
                    "max": year_stats.get("max_year"),
                },
                # embedded_stats mirrors two document_stats fields; kept as a
                # separate block for frontend compatibility, but derived from
                # the same single aggregate query rather than re-counting.
                "embedded_stats": {
                    "indexed": document_stats["ai_indexed"],
                    "pending": document_stats["pending_ai_index"],
                },
                "document_stats": document_stats,
                "results": serialized,
            }
        )


class DocumentDetailView(APIView):
    # Public read (see DocumentIndexView). Saving still requires auth below.
    permission_classes = [AllowAny]

    def get_object(self, pk: int, *, include_markdown: bool):
        documents = Document.objects.publications().select_related("source")
        if not include_markdown:
            documents = documents.without_text()
        document = documents.filter(pk=pk).first() or self._merged_into(documents, pk)
        if document is None:
            raise NotFound("Document not found.")
        return document

    @staticmethod
    def _merged_into(documents, pk: int):
        """The entry a republished file was merged into, so its links still work."""
        copy = (
            Document.objects.filter(pk=pk, doc_kind=Document.DocKind.DUPLICATE)
            .exclude(reference="")
            .without_text()
            .first()
        )
        if copy is None:
            return None
        same_law = documents.filter(source=copy.source_id, reference=copy.reference)
        return same_law.order_by("pk").first()

    def get(self, request, pk: int):
        include_markdown = str(
            request.query_params.get("include_markdown", "")
        ).lower() in {
            "1",
            "true",
            "yes",
        }
        document = self.get_object(pk, include_markdown=include_markdown)
        serializer_class = (
            DocumentTextSerializer if include_markdown else DocumentDetailSerializer
        )
        return Response(
            serializer_class(
                document, context=_serializer_context(request, [document])
            ).data
        )


class SavedDocumentListView(APIView):
    def get(self, request):
        queryset = (
            Document.objects.without_text()
            .filter(saved_by__user=request.user)
            .order_by("-saved_by__created_at", "title")
            .distinct()
        )
        paginator = DocumentPagination()
        paginated_queryset: list[Document] = (
            paginator.paginate_queryset(queryset, request) or []
        )
        serialized = DocumentSerializer(
            paginated_queryset,
            many=True,
            context=_serializer_context(request, paginated_queryset),
        ).data
        return Response(
            {
                **paginator.summary(),
                "results": serialized,
            }
        )


class SavedDocumentToggleView(APIView):
    def _document(self, pk: int):
        try:
            return Document.objects.without_text().get(pk=pk)
        except Document.DoesNotExist as exc:
            raise NotFound("Document not found.") from exc

    def post(self, request, pk: int):
        document = self._document(pk)
        saved, created = SavedDocument.objects.get_or_create(
            user=request.user, document=document
        )
        if created:
            logger.info("User %s saved document %s", request.user.pk, document.pk)
        data = DocumentSerializer(
            document,
            context={
                "request": request,
                "saved_document_lookup": {document.pk: saved.created_at},
            },
        ).data
        return Response(
            data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )

    def delete(self, request, pk: int):
        document = self._document(pk)
        deleted, _ = SavedDocument.objects.filter(
            user=request.user, document=document
        ).delete()
        if deleted:
            logger.info("User %s unsaved document %s", request.user.pk, document.pk)
        data = DocumentSerializer(
            document, context={"request": request, "saved_document_lookup": {}}
        ).data
        return Response(data, status=status.HTTP_200_OK)
