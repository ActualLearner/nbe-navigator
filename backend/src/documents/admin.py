from django.contrib import admin

from .models import Document, SavedDocument


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "filename",
        "category",
        "upload_year",
        "embedded",
        "updated_at",
    )
    search_fields = ("title", "filename", "source_url", "category")
    list_filter = ("category", "embedded", "upload_year")


@admin.register(SavedDocument)
class SavedDocumentAdmin(admin.ModelAdmin):
    list_display = ("user", "document", "created_at")
    search_fields = ("user__email", "document__title", "document__filename")
    list_filter = ("created_at",)
