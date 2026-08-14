from django.db import models


class Source(models.Model):
    NBE_SLUG = "nbe"

    slug = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=255)
    institution = models.CharField(max_length=255)
    homepage_url = models.URLField(max_length=1000)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["slug"]

    def __str__(self):
        return self.name


class Document(models.Model):
    class DocKind(models.TextChoices):
        FILE = "file", "File"
        HTML_PAGE = "html_page", "HTML page"

    filename = models.CharField(max_length=255)
    title = models.CharField(max_length=500, blank=True)
    source = models.ForeignKey(
        Source,
        on_delete=models.PROTECT,
        related_name="documents",
    )
    doc_kind = models.CharField(
        max_length=20,
        choices=DocKind.choices,
        default=DocKind.FILE,
    )
    source_url = models.URLField(max_length=1000, unique=True)
    source_page = models.URLField(max_length=1000, blank=True)
    category = models.CharField(max_length=255, blank=True)
    upload_year = models.PositiveSmallIntegerField(null=True, blank=True)
    upload_month = models.PositiveSmallIntegerField(null=True, blank=True)
    # Official date printed on the document (parsed from content/title), as
    # opposed to upload_year/month (NBE CMS upload path) and created_at (when
    # we first indexed the file).
    publication_date = models.DateField(null=True, blank=True)
    embedded = models.BooleanField(default=False)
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


class SavedDocument(models.Model):
    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="saved_documents",
    )
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name="saved_by",
    )
    note = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "document"],
                name="documents_saved_unique_user_document",
            )
        ]
        indexes = [
            models.Index(
                fields=["user", "-created_at"], name="documents_saved_user_idx"
            ),
            models.Index(fields=["document"], name="documents_saved_doc_idx"),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} saved {self.document}"
