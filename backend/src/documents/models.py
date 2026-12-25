from django.db import models
from django.db.models import BooleanField, ExpressionWrapper, Q

# The full extracted text is ~90% of a documents row. Metadata paths (lists,
# registration, alerts) must never load it: the hourly sync and the library
# list pulling it is what overran the database egress quota in Dec 2026.
TEXT_FIELD = "extracted_markdown"


class DocumentQuerySet(models.QuerySet):
    def publications(self):
        """What people see and count: files, without web pages or duplicates.

        Web pages are read only to answer questions (D3, #70). A file is listed once
        it has been read. Until then all we have is a title and a link from the
        institution's site, and in December 2026 thirteen of those led to test pages
        and scripts.
        """
        return self.filter(Document.published())

    def without_text(self):
        """Defer the extracted text; annotate ``has_text`` computed in SQL."""
        # Compared with "" and not searched for a letter: Postgres knows the size
        # of a text without reading it, and the library asks this of every
        # document. persist_extracted_markdown stores blanks as "".
        has_text = Q(**{f"{TEXT_FIELD}__isnull": False}) & ~Q(**{TEXT_FIELD: ""})
        return self.defer(TEXT_FIELD).annotate(
            has_text=ExpressionWrapper(has_text, output_field=BooleanField())
        )


class Source(models.Model):
    NBE_SLUG = "nbe"

    slug = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=255)
    institution = models.CharField(max_length=255)
    homepage_url = models.URLField(max_length=1000)
    active = models.BooleanField(default=True)
    # Category vocabulary this source's connector declares (#95): a list of
    # {"name": str, "aliases": [str, ...]} entries. Names are the exact
    # Document.category strings retrieval filters on; aliases are synonym
    # phrases chat's question signals must also recognize.
    category_vocab = models.JSONField(default=list, blank=True)
    # Alert suppression (#77): events fire only for documents discovered
    # after the source's first successful harvest, so a new source's initial
    # backfill never blasts subscribers. Flipped at the end of harvest_source.
    backfill_completed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["slug"]

    def __str__(self):
        return self.name


class HarvestRun(models.Model):
    """One record per source per sync_docs run (D10 context, PRD §12).

    Written by ``sync_docs`` so scheduled production runs are never silent:
    started/finished timestamps, per-stage counts, truncated error text, and
    the triggering mode. Rows are immutable-ish — the command creates one at
    invocation start and updates it as stages complete.
    """

    class Trigger(models.TextChoices):
        SCHEDULER = "scheduler", "Scheduler"
        MANUAL = "manual", "Manual"
        CLI = "cli", "CLI"

    class Mode(models.TextChoices):
        # Quick: hourly, stops at known documents. Full: daily reconcile.
        QUICK = "quick", "Quick"
        FULL = "full", "Full"

    source = models.ForeignKey(
        Source,
        on_delete=models.PROTECT,
        related_name="harvest_runs",
    )
    trigger = models.CharField(
        max_length=20,
        choices=Trigger.choices,
        default=Trigger.CLI,
    )
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.FULL)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    discovered = models.PositiveIntegerField(default=0)
    new_documents = models.PositiveIntegerField(default=0)
    extracted = models.PositiveIntegerField(default=0)
    embedded = models.PositiveIntegerField(default=0)
    summarized = models.PositiveIntegerField(default=0)
    failed = models.PositiveIntegerField(default=0)
    errors = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(
                fields=["source", "-started_at"], name="documents_run_source_idx"
            ),
        ]

    def __str__(self):
        return f"{self.source.slug} @ {self.started_at:%Y-%m-%d %H:%M}"


class EmbeddingUsage(models.Model):
    """Chunks the ETL sent to the embedding provider on a Los Angeles day.

    The daily chunk budget is enforced from this counter so the ETL leaves
    per-day headroom for chat question embeddings.
    """

    day = models.DateField(unique=True)
    chunks = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.day}: {self.chunks} chunks"


class Document(models.Model):
    class DocKind(models.TextChoices):
        FILE = "file", "File"
        HTML_PAGE = "html_page", "HTML page"
        # The same file under a second address. Kept so its id stays taken, but
        # never listed, counted or read.
        DUPLICATE = "duplicate", "Duplicate"

    filename = models.CharField(max_length=255)
    # In English. The institution's own title is in original_title when that one is
    # Amharic (documents.services.english_titles).
    title = models.CharField(max_length=500, blank=True)
    original_title = models.CharField(
        max_length=500, blank=True, default="", db_default=""
    )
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
    # SHA-256 hex digest of the extracted markdown (#70, D3). HTML pages
    # change in place; a re-harvest skips re-embedding unless this changes.
    content_hash = models.CharField(max_length=64, null=True, blank=True)  # noqa: DJ001  # NULL = never hashed
    embedded = models.BooleanField(default=False)
    # Several passages share one vector (ADR 0006). Redone passage by passage once
    # no document waits for its first vectors.
    rough_vectors = models.BooleanField(default=False, db_default=False)
    # Fetch backoff: consecutive failed downloads, and when to try again.
    # Dead links cost one request per backoff window instead of every run.
    fetch_failures = models.PositiveSmallIntegerField(default=0)
    next_fetch_at = models.DateTimeField(null=True, blank=True)
    # English-only extraction (#69, D4/D5): False when the extracted text is
    # >90% Ethiopic. Those documents are excluded from embedding but remain
    # listed in the index. Default True keeps the pre-D4 corpus embeddable.
    english_extracted = models.BooleanField(default=True)
    # NULL = never extracted; "" = extraction ran and found no text layer (a scan).
    extracted_markdown = models.TextField(blank=True, null=True)  # noqa: DJ001
    # When a scan was read by OCR (#301). NULL = has a text layer, or not read yet.
    ocr_at = models.DateTimeField(null=True, blank=True)
    summary = models.TextField(blank=True, null=True)  # noqa: DJ001  # NULL = not summarized
    # Read from the title and text by documents.services.law_references: this
    # law's own reference ("SBB/97/2025") and those it repeals or amends.
    # The database defaults let code from before the columns keep inserting.
    reference = models.CharField(max_length=60, blank=True, default="", db_default="")
    repeals = models.JSONField(default=list, db_default=[], blank=True)
    amends = models.JSONField(default=list, db_default=[], blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = DocumentQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["source_url"], name="documents_doc_url_idx"),
            models.Index(fields=["embedded"], name="documents_doc_embedded_idx"),
        ]

    def __str__(self):
        return self.title or self.filename

    @staticmethod
    def published(prefix: str = "") -> Q:
        """The condition behind ``publications()``, for queries on other tables."""
        return Q(
            **{
                f"{prefix}doc_kind": Document.DocKind.FILE,
                f"{prefix}{TEXT_FIELD}__isnull": False,
            }
        )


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
