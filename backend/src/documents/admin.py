from django.contrib import admin

from .models import Document, SavedDocument, Source


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("slug", "name", "active", "created_at")
    search_fields = ("slug", "name", "institution", "homepage_url")
    list_filter = ("active",)


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "filename",
        "source",
        "doc_kind",
        "category",
        "upload_year",
        "embedded",
        "updated_at",
    )
    search_fields = ("title", "filename", "source_url", "source__name", "category")
    list_filter = ("source", "doc_kind", "category", "embedded", "upload_year")


@admin.register(SavedDocument)
class SavedDocumentAdmin(admin.ModelAdmin):
    list_display = ("user", "document", "created_at")
    search_fields = ("user__email", "document__title", "document__filename")
    list_filter = ("created_at",)
