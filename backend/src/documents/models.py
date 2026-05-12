from django.db import models


class Document(models.Model):
    filename = models.CharField(max_length=255)
    title = models.CharField(max_length=500, blank=True)
    source_url = models.URLField(max_length=1000, unique=True)
    source_page = models.URLField(max_length=1000, blank=True)
    category = models.CharField(max_length=255, blank=True)
    upload_year = models.PositiveSmallIntegerField(null=True, blank=True)
    upload_month = models.PositiveSmallIntegerField(null=True, blank=True)
    embedded = models.BooleanField(default=False)
    # Optional processing visibility for ETL workers
    processing_by = models.CharField(max_length=64, null=True, blank=True)
    processing_started_at = models.DateTimeField(null=True, blank=True)
    # Extracted and summary fields for markdown storage and summaries
    extracted_markdown = models.TextField(blank=True, null=True)
    summary = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["source_url"], name="documents_doc_url_idx"),
            models.Index(fields=["embedded"], name="documents_doc_embedded_idx"),
        ]

    def __str__(self):
        return self.title or self.filename


class HtmlDocument(models.Model):
    title = models.CharField(max_length=500)
    source_url = models.URLField(max_length=1000, unique=True)
    category = models.CharField(max_length=255)
    content_markdown = models.TextField()
    content_hash = models.CharField(max_length=64)
    embedded = models.BooleanField(default=False)
    last_synced_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["category"], name="documents_html_category_idx"),
            models.Index(fields=["embedded"], name="documents_html_embedded_idx"),
        ]

    def __str__(self):
        return self.title


class ETLConfig(models.Model):
    key = models.CharField(max_length=255, primary_key=True)
    value = models.JSONField()

    def __str__(self):
        return f"ETLConfig({self.key})"
