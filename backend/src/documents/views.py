from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from django.db.models import Count, F, Q, QuerySet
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

if TYPE_CHECKING:
    from .services.library import DatedDocument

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


def _choices(value: str) -> list[str]:
    """The UI selects several at once: "nbe,esx"."""
    return [part.strip() for part in value.split(",") if part.strip()]


def _matching(request, query: str) -> QuerySet[DatedDocument]:
    """The library under every filter except institution and category."""
    params = request.query_params
    embedded = _parse_bool(params.get("embedded", ""), "embedded")
    has_summary = _parse_bool(params.get("has_summary", ""), "has_summary")
    saved = _parse_bool(params.get("saved", ""), "saved")
    year_from = _parse_year(params.get("year_from", ""), "year_from")
    year_to = _parse_year(params.get("year_to", ""), "year_to")
    file_type = params.get("file_type") or params.get("document_type") or ""
    file_type = file_type.strip().lower()

    if year_from and year_to and year_from > year_to:
        raise ValidationError({"year_to": "To year must be after from year."})
    if file_type and file_type not in ALLOWED_FILE_TYPES:
        raise ValidationError(
            {"file_type": "Use pdf, doc, docx, xls, xlsx, csv, zip, html, or other."}
        )
    if saved is not None and not request.user.is_authenticated:
        # This endpoint is public; the saved facet only makes sense for a
        # signed-in user. Reject rather than 500 on AnonymousUser.
        raise ValidationError({"saved": "Sign in to filter by saved documents."})

    # The detail endpoint 404s for what the library leaves out.
    queryset = library_documents()
    if query:
        queryset = search_documents(queryset, query)
    if embedded is not None:
        queryset = queryset.filter(embedded=embedded)
    if has_summary is not None:
        without = Q(summary="") | Q(summary__isnull=True)
        queryset = queryset.filter(~without if has_summary else without)
    if saved is not None:
        # At most one row per reader and document, so the join repeats nothing.
        mine = Q(saved_by__user=request.user)
        queryset = queryset.filter(mine) if saved else queryset.exclude(mine)
    if year_from:
        queryset = queryset.filter(pub_year__gte=year_from)
    if year_to:
        queryset = queryset.filter(pub_year__lte=year_to)
    if file_type:
        queryset = _apply_file_type_filter(queryset, file_type)
    return _apply_recent_filter(queryset, (params.get("recent") or "").strip().lower())


def _ordered(
    queryset: QuerySet[DatedDocument], sort: str, query: str
) -> QuerySet[DatedDocument]:
    if sort == "relevance" and query:
        return best_match_first(queryset, query)
    if sort in {"relevance", "-upload_year"}:
        return newest_published_first(queryset)
    if sort == "upload_year":
        return queryset.order_by(
            F("pub_year").asc(nulls_last=True),
            F("pub_month").asc(nulls_last=True),
            F("pub_day").asc(nulls_last=True),
            "title",
            "-created_at",
        )
    if sort.removeprefix("-") == "created_at":
        return queryset.order_by(sort)
    if sort.removeprefix("-") in {"title", "category", "filename"}:
        return queryset.order_by(sort, "-created_at")
    raise ValidationError({"sort": "Use a supported sort value."})


class DocumentIndexView(APIView):
    # Public read: the document corpus is shared, indexable content. Anonymous
    # requests resolve to AnonymousUser (auth returns None for no token) and
    # _saved_lookup_for() returns {} for them, so saved_by_current_user=false.
    permission_classes = [AllowAny]

    def get(self, request):
        params = request.query_params
        query = (params.get("q") or "").strip()
        sort = (params.get("sort") or "").strip()
        sort = sort or ("relevance" if query else "-created_at")

        # Each facet counts what the *other* filters leave, so its numbers stay
        # stable while people pick from it. Institutions also narrow categories.
        matching = _matching(request, query)
        sources = (
            matching.values("source__slug", "source__name")
            .annotate(total=Count("pk"))
            .order_by("source__slug")
        )
        if slugs := _choices((params.get("source") or "").lower()):
            # Fail closed: unknown slugs simply contribute no documents.
            matching = matching.filter(source__slug__in=slugs)
        category_counts = dict(
            matching.exclude(category="")
            .exclude(category__isnull=True)
            .order_by("category")
            .values_list("category")
            .annotate(total=Count("pk"))
        )
        if names := _choices(params.get("category") or ""):
            matching = matching.filter(category__in=names)

        paginator = DocumentPagination()
        documents: list[Document] = (
            paginator.paginate_queryset(_ordered(matching, sort, query), request) or []
        )
        context = _serializer_context(request, documents)
        return Response(
            {
                **paginator.summary(),
                "categories": sorted(category_counts),
                "category_counts": category_counts,
                "sources": [
                    {
                        "slug": row["source__slug"],
                        "name": row["source__name"],
                        "count": row["total"],
                    }
                    for row in sources
                ],
                "results": DocumentSerializer(
                    documents, many=True, context=context
                ).data,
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
