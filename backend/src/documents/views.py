from __future__ import annotations

from datetime import date

from django.db.models import Max, Min, Q
from django.http import Http404
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Document
from .serializers import DocumentDetailSerializer, DocumentSerializer


class DocumentPagination(PageNumberPagination):
    page_size = 24
    page_size_query_param = "page_size"
    max_page_size = 48
    page_query_param = "page"


class DocumentIndexView(APIView):
    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        category = (request.query_params.get("category") or "").strip()
        sort = (request.query_params.get("sort") or "-created_at").strip()
        embedded_filter = (request.query_params.get("embedded") or "").strip().lower()
        has_summary = (request.query_params.get("has_summary") or "").strip().lower()
        year_from = request.query_params.get("year_from", "").strip()
        year_to = request.query_params.get("year_to", "").strip()

        # Build queryset with all filters applied
        queryset = Document.objects.all()

        # Text search across multiple fields
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(filename__icontains=query)
                | Q(category__icontains=query)
                | Q(summary__icontains=query)
                | Q(source_page__icontains=query)
                | Q(source_url__icontains=query)
            )

        # Category filter
        if category:
            queryset = queryset.filter(category=category)

        # Embedded status filter
        if embedded_filter == "true":
            queryset = queryset.filter(embedded=True)
        elif embedded_filter == "false":
            queryset = queryset.filter(embedded=False)

        # Has summary filter
        if has_summary == "true":
            queryset = queryset.exclude(summary="").exclude(summary__isnull=True)
        elif has_summary == "false":
            queryset = queryset.filter(Q(summary="") | Q(summary__isnull=True))

        # Year range filter (in database, not Python)
        if year_from:
            try:
                queryset = queryset.filter(upload_year__gte=int(year_from))
            except ValueError:
                pass

        if year_to:
            try:
                queryset = queryset.filter(upload_year__lte=int(year_to))
            except ValueError:
                pass

        # Validate and apply sorting
        allowed_sorts = {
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
            sort = "-created_at"

        # Apply secondary sort for consistent ordering
        if sort in {"title", "category", "filename", "upload_year"}:
            queryset = queryset.order_by(sort, "-created_at")
        elif sort in {"created_at", "-created_at"}:
            queryset = queryset.order_by(sort)
        else:
            queryset = queryset.order_by(sort, "-created_at")

        # Get contextual categories (only from filtered results)
        categories = sorted(
            set(
                queryset.exclude(category="")
                .exclude(category__isnull=True)
                .values_list("category", flat=True)
            )
        )

        # Get year range from filtered results
        year_stats = queryset.aggregate(
            min_year=Min("upload_year"),
            max_year=Max("upload_year"),
        )
        min_year = year_stats.get("min_year")
        max_year = year_stats.get("max_year")

        # Count embedded vs unembedded in filtered results
        embedded_count = queryset.filter(embedded=True).count()
        unembedded_count = queryset.filter(embedded=False).count()

        # Apply DRF pagination
        paginator = DocumentPagination()
        paginated_queryset = paginator.paginate_queryset(queryset, request)
        serialized = DocumentSerializer(paginated_queryset, many=True).data

        return Response(
            {
                "count": paginator.page.paginator.count,
                "total_pages": paginator.page.paginator.num_pages,
                "next": paginator.get_next_link(),
                "previous": paginator.get_previous_link(),
                "categories": categories,
                "year_range": {"min": min_year, "max": max_year},
                "embedded_stats": {
                    "indexed": embedded_count,
                    "pending": unembedded_count,
                },
                "results": serialized,
            }
        )


class DocumentDetailView(APIView):
    def get(self, request, pk: int):
        try:
            document = Document.objects.get(pk=pk)
        except Document.DoesNotExist as exc:
            raise Http404 from exc

        include_markdown = str(
            request.query_params.get("include_markdown", "")
        ).lower() in {
            "1",
            "true",
            "yes",
        }
        serializer_class = (
            DocumentDetailSerializer if include_markdown else DocumentSerializer
        )
        return Response(serializer_class(document).data)
