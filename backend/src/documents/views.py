from __future__ import annotations

from datetime import date
from math import ceil

from django.db.models import Q
from django.http import Http404
from django.utils.dateparse import parse_date
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Document
from .serializers import DocumentDetailSerializer, DocumentSerializer


def _normalize_publication_date(document: Document) -> date | None:
	if not document.upload_year:
		return None
	month = document.upload_month or 1
	try:
		return date(document.upload_year, month, 1)
	except ValueError:
		return None


def _parse_range_date(value: str | None) -> date | None:
	if not value:
		return None

	parsed = parse_date(value)
	if parsed:
		return parsed

	try:
		year, month = value.split("-", 1)
		return date(int(year), int(month), 1)
	except (ValueError, TypeError):
		return None


def _document_matches_date_range(document: Document, start: date | None, end: date | None) -> bool:
	publication_date = _normalize_publication_date(document)
	if publication_date is None:
		return start is None and end is None
	if start and publication_date < start:
		return False
	if end and publication_date > end:
		return False
	return True


class DocumentIndexView(APIView):
	def get(self, request):
		query = (request.query_params.get("q") or "").strip()
		category = (request.query_params.get("category") or "").strip()
		sort = (request.query_params.get("sort") or "-created_at").strip()
		page = max(1, int(request.query_params.get("page") or 1))
		page_size = min(max(1, int(request.query_params.get("page_size") or 24)), 48)
		start_date = _parse_range_date(request.query_params.get("start_date"))
		end_date = _parse_range_date(request.query_params.get("end_date"))

		queryset = Document.objects.all()

		if query:
			queryset = queryset.filter(
				Q(title__icontains=query)
				| Q(filename__icontains=query)
				| Q(category__icontains=query)
				| Q(summary__icontains=query)
				| Q(source_page__icontains=query)
				| Q(source_url__icontains=query)
			)

		if category:
			queryset = queryset.filter(category=category)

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

		queryset = queryset.order_by(sort, "-created_at") if sort in {"title", "category", "filename", "upload_year", "created_at"} else queryset.order_by(sort)

		documents = [
			document
			for document in queryset
			if _document_matches_date_range(document, start_date, end_date)
		]

		count = len(documents)
		total_pages = max(1, ceil(count / page_size)) if count else 1
		start = (page - 1) * page_size
		end = start + page_size
		results = documents[start:end]

		categories = sorted(
			{
				value
				for value in Document.objects.exclude(category="")
				.exclude(category__isnull=True)
				.values_list("category", flat=True)
			}
		)

		return Response(
			{
				"count": count,
				"total_pages": total_pages,
				"categories": categories,
				"results": DocumentSerializer(results, many=True).data,
			}
		)


class DocumentDetailView(APIView):
	def get(self, request, pk: int):
		try:
			document = Document.objects.get(pk=pk)
		except Document.DoesNotExist as exc:
			raise Http404 from exc

		include_markdown = str(request.query_params.get("include_markdown", "")).lower() in {
			"1",
			"true",
			"yes",
		}
		serializer_class = DocumentDetailSerializer if include_markdown else DocumentSerializer
		return Response(serializer_class(document).data)

