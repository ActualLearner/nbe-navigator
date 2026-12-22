from urllib.parse import urlparse

from rest_framework import serializers

from alerts.models import WatchlistEntry

from .models import TEXT_FIELD, Document, Source


def _filename_from_url(url: str) -> str:
    path = urlparse(url or "").path.rstrip("/")
    return path.rsplit("/", 1)[-1] if path else ""


def _extension_for(obj) -> str:
    name = (obj.filename or _filename_from_url(obj.source_url)).lower()
    if "." not in name:
        return ""
    return name.rsplit(".", 1)[-1]


def _host(url: str) -> str:
    host = urlparse(url or "").hostname or ""
    return host.removeprefix("www.")


class DocumentSerializer(serializers.ModelSerializer):
    display_title = serializers.SerializerMethodField()
    publication_date = serializers.SerializerMethodField()
    file_type = serializers.SerializerMethodField()
    file_extension = serializers.SerializerMethodField()
    source_host = serializers.SerializerMethodField()
    source_page_host = serializers.SerializerMethodField()
    # The Source institution (D2) — not to be confused with source_host,
    # which is the hostname of the file URL. Rows and detail both surface
    # the institution so multi-source rows are distinguishable (#76).
    source_slug = serializers.CharField(source="source.slug", read_only=True)
    source_name = serializers.CharField(source="source.name", read_only=True)
    has_summary = serializers.SerializerMethodField()
    has_extracted_text = serializers.SerializerMethodField()
    # The text was read from page images, so it may contain mistakes (#301).
    text_from_scan = serializers.SerializerMethodField()
    saved_by_current_user = serializers.SerializerMethodField()
    saved_at = serializers.SerializerMethodField()
    metadata = serializers.SerializerMethodField()
    # A search hit whose title does not show why it matched.
    found_in_text = serializers.SerializerMethodField()

    def get_found_in_text(self, obj) -> bool:
        return getattr(obj, "in_title", None) is False

    # "draft", or "replaced" or "amended" by a later law; "" when nothing says so.
    status = serializers.SerializerMethodField()

    def get_status(self, obj) -> str:
        book = self.context.get("law_book")
        return book.status(obj.pk).label if book else ""

    def get_display_title(self, obj) -> str:
        return (
            obj.title
            or obj.filename
            or _filename_from_url(obj.source_url)
            or "Untitled document"
        )

    def get_publication_date(self, obj) -> str | None:
        # Prefer the date parsed from the document itself; fall back to the
        # coarser WordPress upload-path year/month.
        if obj.publication_date:
            # Dates that only name a month are stored as its first day. Showing
            # "Dec 1" for them would be a guess; "Dec 2026" is true either way.
            if obj.publication_date.day == 1:
                return f"{obj.publication_date:%Y-%m}"
            return obj.publication_date.isoformat()
        if obj.upload_year and obj.upload_month:
            return f"{obj.upload_year}-{obj.upload_month:02d}"
        if obj.upload_year:
            return str(obj.upload_year)
        return None

    def get_file_type(self, obj) -> str:
        extension = _extension_for(obj)
        if extension in {"pdf", "doc", "docx", "xls", "xlsx", "csv", "zip"}:
            return extension
        if extension in {"html", "htm"}:
            return "html"
        return "other"

    def get_file_extension(self, obj) -> str:
        return _extension_for(obj)

    def get_source_host(self, obj) -> str:
        return _host(obj.source_url)

    def get_source_page_host(self, obj) -> str:
        return _host(obj.source_page)

    def get_has_summary(self, obj) -> bool:
        return bool((obj.summary or "").strip())

    def get_has_extracted_text(self, obj) -> bool:
        if TEXT_FIELD in obj.get_deferred_fields():
            # Never lazily load the full text to answer a yes/no question.
            if not hasattr(obj, "has_text"):
                raise RuntimeError(
                    "Document loaded with deferred text but without has_text; "
                    "query it via Document.objects.without_text()."
                )
            return bool(obj.has_text)
        return bool((obj.extracted_markdown or "").strip())

    def get_text_from_scan(self, obj) -> bool:
        return obj.ocr_at is not None and self.get_has_extracted_text(obj)

    def _saved_lookup(self):
        return self.context.get("saved_document_lookup") or {}

    def get_saved_by_current_user(self, obj) -> bool:
        return obj.pk in self._saved_lookup()

    def get_saved_at(self, obj) -> str | None:
        value = self._saved_lookup().get(obj.pk)
        return value.isoformat() if value else None

    def get_metadata(self, obj) -> dict:
        return {
            "display_title": self.get_display_title(obj),
            "publication_year": (
                obj.publication_date.year if obj.publication_date else obj.upload_year
            ),
            "publication_month": (
                obj.publication_date.month if obj.publication_date else obj.upload_month
            ),
            "source_host": self.get_source_host(obj),
            "source_page_host": self.get_source_page_host(obj),
            "file_extension": self.get_file_extension(obj),
            "has_summary": self.get_has_summary(obj),
            "has_extracted_text": self.get_has_extracted_text(obj),
            "is_ai_indexed": bool(obj.embedded),
        }

    class Meta:
        model = Document
        fields = [
            "id",
            "display_title",
            "title",
            "original_title",
            "filename",
            "category",
            "upload_year",
            "upload_month",
            "publication_date",
            "file_type",
            "file_extension",
            "source_url",
            "source_host",
            "source_slug",
            "source_name",
            "source_page",
            "source_page_host",
            "summary",
            "has_summary",
            "has_extracted_text",
            "text_from_scan",
            "embedded",
            "saved_by_current_user",
            "saved_at",
            "metadata",
            "found_in_text",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DocumentDetailSerializer(DocumentSerializer):
    law = serializers.SerializerMethodField()
    # Following means an email when a later law changes this one.
    can_follow = serializers.SerializerMethodField()
    follow_id = serializers.SerializerMethodField()

    def get_can_follow(self, obj) -> bool:
        """Only a law that later laws can name, and that none has replaced yet."""
        status = self.context["law_book"].status(obj.pk).label
        return bool(obj.reference) and status not in ("replaced", "draft")

    def get_follow_id(self, obj) -> int | None:
        user = self.context["request"].user
        if not user.is_authenticated:
            return None
        entries = WatchlistEntry.objects.filter(user=user, document=obj)
        return entries.values_list("pk", flat=True).first()

    def get_law(self, obj) -> dict[str, list[dict] | bool]:
        """The laws in the library that this one replaces, changes, or gave way to."""
        status = self.context["law_book"].status(obj.pk)
        return {
            "replaced_by": [law.as_link() for law in status.replaced_by],
            "amended_by": [law.as_link() for law in status.amended_by],
            "replaces": [law.as_link() for law in status.replaces],
            "amends": [law.as_link() for law in status.amends],
            "draft": status.draft,
        }

    class Meta(DocumentSerializer.Meta):
        fields = DocumentSerializer.Meta.fields + ["law", "can_follow", "follow_id"]


class DocumentTextSerializer(DocumentDetailSerializer):
    class Meta(DocumentDetailSerializer.Meta):
        fields = DocumentDetailSerializer.Meta.fields + ["extracted_markdown"]


class SourceSerializer(serializers.ModelSerializer):
    document_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Source
        fields = ["slug", "name", "document_count"]
        read_only_fields = fields
