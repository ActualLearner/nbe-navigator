from rest_framework import serializers

from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    publication_date = serializers.SerializerMethodField()
    file_type = serializers.SerializerMethodField()

    def get_publication_date(self, obj) -> str | None:
        if obj.upload_year and obj.upload_month:
            return f"{obj.upload_year}-{obj.upload_month:02d}"
        if obj.upload_year:
            return str(obj.upload_year)
        return None

    def get_file_type(self, obj) -> str:
        name = (obj.filename or "").lower()
        if name.endswith(".pdf"):
            return "pdf"
        if name.endswith((".html", ".htm")):
            return "html"
        if name.endswith(".docx"):
            return "docx"
        return "other"

    class Meta:
        model = Document
        fields = [
            "id",
            "title",
            "filename",
            "category",
            "publication_date",
            "file_type",
            "source_url",
            "source_page",
            "summary",
            "embedded",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DocumentDetailSerializer(DocumentSerializer):
    class Meta(DocumentSerializer.Meta):
        fields = DocumentSerializer.Meta.fields + ["extracted_markdown"]
