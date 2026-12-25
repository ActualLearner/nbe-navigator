"""ETL orchestrator — harvest, embed, summarize."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Collection, Iterator
from datetime import datetime, timedelta
from pathlib import Path

import requests
from django.conf import settings
from django.db.models import (
    BooleanField,
    Case,
    ExpressionWrapper,
    F,
    Q,
    QuerySet,
    Sum,
    When,
)
from django.db.models.functions import Length
from django.utils import timezone

from alerts.services.events import record_new_document_event
from core.llm import LLMUnavailableError, ProviderAuthError
from documents.connectors.base import (
    INTER_REQUEST_DELAY,
    Connector,
    DiscoveredItem,
    build_requests_session,
)
from documents.models import Document, Source
from documents.services import ocr
from documents.services.chunking import NEW_CHARACTERS_PER_CHUNK
from documents.services.embedder import (
    ROUGH_CHUNKS_PER_VECTOR,
    EmbedPass,
    embed_document,
)
from documents.services.embedding_lock import embedding_run_lock, ocr_run_lock
from documents.services.errors import (
    DailyQuotaError,
    EmbeddingDeferred,
    EmbeddingTooLarge,
    NotADocumentError,
)
from documents.services.extractor import extract_pdf_to_text, markdown_has_content
from documents.services.html_harvester import harvest_html_page
from documents.services.language_filter import (
    NON_ENGLISH_RATIO,
    EnglishFilterResult,
    filter_english_blocks,
)
from documents.services.law_references import LAW_CATEGORY, law_fields
from documents.services.law_status import LawBook
from documents.services.pdf_harvester import (
    HarvestSummary,
    PendingItem,
    download_pdf_to_file,
    register_document,
)
from documents.services.publication_date import parse_publication_date
from documents.services.republished import merge_republished

logger = logging.getLogger(__name__)


def _record_alert_event(document: Document) -> None:
    """Best-effort alert event capture (#77, #188): must never fail or slow harvest."""
    try:
        record_new_document_event(document)
    except Exception:
        logger.exception("Alert event capture failed for document %s", document.pk)


def _merge_republished(document: Document) -> None:
    """Best effort: a file listed twice is better than a harvest that stops."""
    try:
        merge_republished(Document.objects.get(pk=document.pk))
    except Exception:
        logger.exception("Could not merge document %s", document.pk)


def _delete_temp_pdf(pdf_path: Path) -> None:
    try:
        pdf_path.unlink()
    except FileNotFoundError:
        return
    except Exception:
        logger.warning("Failed to delete temp PDF %s", pdf_path, exc_info=True)


def _extract_markdown_from_temp_pdf(document: Document, pdf_path: Path) -> str:
    title = document.title or document.filename
    try:
        return extract_pdf_to_text(pdf_path, title=title)
    finally:
        _delete_temp_pdf(pdf_path)


def persist_extracted_markdown(
    document: Document, markdown_text: str, listing_date: str | None = None
) -> EnglishFilterResult:
    """Filter Amharic blocks (D4) and persist the English-only markdown (D5).

    The raw bilingual text is never stored: ``extracted_markdown`` receives
    the filtered English text, and documents that are >90% Ethiopic overall
    get ``english_extracted=False``. Publication-date parsing runs on the
    filtered text (issue dates are printed in the English sections).
    """
    result = filter_english_blocks(markdown_text)
    updates: dict[str, object] = {
        # "" says that there is no text (DocumentQuerySet.without_text).
        "extracted_markdown": result.markdown if result.markdown.strip() else "",
        "english_extracted": result.is_english,
        **law_fields(document, result.markdown),
    }
    publication_date = parse_publication_date(
        result.markdown,
        title=document.title or document.filename,
        upload_year=document.upload_year,
        upload_month=document.upload_month,
        listing_date=listing_date,
    )
    if publication_date:
        updates["publication_date"] = publication_date
    Document.objects.filter(pk=document.pk).update(**updates)
    if not result.is_english:
        logger.warning(
            "Document %s is >%.0f%% Ethiopic — flagged english_extracted=False",
            document.pk,
            NON_ENGLISH_RATIO * 100,
        )
    return result


# Failed downloads wait 1h, 2h, 4h, ... capped at a week before the next try.
FETCH_BACKOFF_BASE = timedelta(hours=1)
FETCH_BACKOFF_MAX = timedelta(days=7)


def fetch_backoff(failures: int) -> timedelta:
    if failures <= 0:
        return timedelta(0)
    return min(FETCH_BACKOFF_BASE * (2 ** min(failures - 1, 16)), FETCH_BACKOFF_MAX)


def _record_fetch_failure(document: Document) -> None:
    Document.objects.filter(pk=document.pk).update(
        fetch_failures=F("fetch_failures") + 1
    )
    failures = Document.objects.values_list("fetch_failures", flat=True).get(
        pk=document.pk
    )
    Document.objects.filter(pk=document.pk).update(
        next_fetch_at=timezone.now() + fetch_backoff(failures)
    )


def _unlisted_files(source: Source, listed: set[str]) -> list[PendingItem]:
    """Registered files that still have no text and that no listing shows any more.

    A file can leave the listing before its first successful download. Discovery
    never yields it again, so it is picked up from the library instead.
    """
    due = Q(next_fetch_at__isnull=True) | Q(next_fetch_at__lte=timezone.now())
    unread = (
        Document.objects.filter(
            due,
            source=source,
            doc_kind=Document.DocKind.FILE,
            extracted_markdown__isnull=True,
        )
        .exclude(source_url__in=listed)
        .defer("extracted_markdown")
    )
    return [
        PendingItem(
            document=document,
            item=DiscoveredItem(
                source_url=document.source_url,
                title=document.title,
                category=document.category,
                source_page=document.source_page,
                upload_year=document.upload_year,
                upload_month=document.upload_month,
            ),
        )
        for document in unread
    ]


def _harvest_pages(
    pending: list[PendingItem], http: requests.Session, summary: HarvestSummary
) -> None:
    for entry in pending:
        document = entry.document
        status, error = harvest_html_page(document, session=http)
        if status == "updated":
            summary.extracted += 1
            # D3: a changed web page is indexed again, and nobody is alerted.
            # The filter ran inside harvest_html_page; re-read the flag it
            # persisted so all-Amharic pages surface in the harvest output.
            document.refresh_from_db(fields=["english_extracted"])
            if not document.english_extracted:
                summary.non_english += 1
            logger.info("Harvested HTML page %s", document.source_url)
        elif status == "unchanged":
            summary.duplicates_skipped += 1
            logger.info(
                "HTML page unchanged, skipping re-embed: %s", document.source_url
            )
        else:
            summary.errors.append(error or f"{document.source_url}: harvest failed")


def _harvest_files(
    pending: list[PendingItem], http: requests.Session, summary: HarvestSummary
) -> None:
    total_files = len(pending)
    for index, entry in enumerate(pending, start=1):
        document, item = entry.document, entry.item
        label = document.filename or document.title or item.source_page
        try:
            logger.info("Downloading file %d/%d: %s", index, total_files, label)
            time.sleep(INTER_REQUEST_DELAY)
            pdf_path = download_pdf_to_file(
                item.source_url,
                session=http,
                label=label,
                position=index,
                total=total_files,
            )
        except (requests.RequestException, NotADocumentError) as exc:
            logger.warning("Failed to download PDF %s", item.source_url, exc_info=True)
            summary.errors.append(f"{item.source_url}: {exc}")
            _record_fetch_failure(document)
            continue
        except Exception:
            logger.exception("Failed to download PDF %s", item.source_url)
            summary.errors.append(f"{item.source_url}: download failed")
            _record_fetch_failure(document)
            continue

        try:
            logger.info("Extracting file %d/%d: %s", index, total_files, label)
            markdown_text = _extract_markdown_from_temp_pdf(document, pdf_path)
        except NotADocumentError as exc:
            logger.warning("Could not read %s: %s", document.source_url, exc)
            summary.errors.append(f"{document.source_url}: {exc}")
            _record_fetch_failure(document)
            continue
        except Exception:
            logger.exception("Error extracting %s", document.filename)
            summary.errors.append(f"{document.source_url}: extraction failed")
            _record_fetch_failure(document)
            continue

        result = persist_extracted_markdown(
            document, markdown_text, listing_date=item.listing_date
        )
        Document.objects.filter(pk=document.pk).update(
            fetch_failures=0, next_fetch_at=None
        )
        _merge_republished(document)
        if not result.is_english:
            summary.non_english += 1
        summary.extracted += 1
        logger.info(
            "Completed extraction for file %d/%d: %s", index, total_files, label
        )


def harvest_source(connector: Connector, *, quick: bool = False) -> HarvestSummary:
    """Run one source connector's harvest: discover, register, download, extract.

    ``quick`` (hourly sync) stops discovery at already-registered documents and
    skips informational HTML pages; a full sync (daily) walks everything.

    Discovery stats (pages visited, page errors) come from the connector;
    registration and download/extract stats are collected here. One broken
    page or download never aborts the rest of the run — errors accumulate in
    ``summary.errors``.
    """
    summary = HarvestSummary()
    http = build_requests_session()
    source = connector.source

    pending: list[PendingItem] = []
    pending_html: list[PendingItem] = []
    seen_urls: set[str] = set()
    # One metadata-only query answers, per known document: is it registered,
    # was extraction attempted (extracted_markdown NULL = never, "" = tried
    # but no text layer), and is its download inside a fetch backoff?
    known_urls: set[str] = set()
    attempted_urls: set[str] = set()
    backoff_until: dict[str, datetime] = {}
    for url, page, attempted, next_fetch_at in Document.objects.filter(
        source=source
    ).values_list(
        "source_url",
        "source_page",
        ExpressionWrapper(
            Q(extracted_markdown__isnull=False), output_field=BooleanField()
        ),
        "next_fetch_at",
    ):
        known_urls.add(url)
        if page:
            known_urls.add(page)
        if attempted:
            attempted_urls.add(url)
        if next_fetch_at:
            backoff_until[url] = next_fetch_at
    connector.prepare(quick=quick, known_urls=known_urls)
    now = timezone.now()
    for item in connector.discover():
        # A document can surface on several seed categories or detail pages;
        # register each source_url once per run.
        if item.source_url in seen_urls:
            continue
        seen_urls.add(item.source_url)
        summary.pdf_links_found += 1

        document, created = register_document(item, source=source)

        if created:
            summary.documents_created += 1
            _record_alert_event(document)

        if item.doc_kind == Document.DocKind.HTML_PAGE:
            if quick:
                continue  # informational pages change rarely; full sync checks
            # HTML pages are hash-checked on every full run (D3): they change in
            # place, so the PDF "already extracted" skip must not apply.
            pending_html.append(
                PendingItem(document=document, item=item, is_new=created)
            )
            continue

        # Embedded and already-attempted documents are skipped so scanned PDFs
        # aren't re-downloaded on every run.
        if document.embedded or item.source_url in attempted_urls:
            summary.duplicates_skipped += 1
            continue
        retry_at = backoff_until.get(item.source_url)
        if retry_at and retry_at > now:
            summary.backed_off += 1
            continue

        pending.append(PendingItem(document=document, item=item))

    _harvest_pages(pending_html, http, summary)

    summary.pages_visited = connector.pages_visited
    summary.errors.extend(connector.errors)

    # First successful harvest completes the backfill: from the next run on,
    # genuinely-new documents raise alert events (#77).
    if not source.backfill_completed:
        Source.objects.filter(pk=source.pk).update(backfill_completed=True)

    pending += _unlisted_files(source, seen_urls)
    _harvest_files(pending, http, summary)
    return summary


_LAW = Q(category__iregex=LAW_CATEGORY.pattern)
_IS_LAW = ExpressionWrapper(_LAW, output_field=BooleanField())


def _short_laws_first(queryset: QuerySet[Document]) -> QuerySet[Document]:
    """Order the embedding backlog so each day's budget covers the most documents.

    Rules in force come first, and what was registered this week goes ahead of the
    older ones. Then the shortest: one long report costs as much as 50 directives. A
    proclamation counts as a tenth of its length. It is the law the directives
    fill in, so it must not wait for all of them because it is long.
    """
    length = Length("extracted_markdown")
    weight = Case(
        When(category__icontains="proclamation", then=length / 10), default=length
    )
    in_force = ExpressionWrapper(
        _LAW & ~Q(pk__in=LawBook.load().replaced_ids()),
        output_field=BooleanField(),
    )
    is_new = ExpressionWrapper(
        Q(created_at__gte=timezone.now() - timedelta(days=7)),
        output_field=BooleanField(),
    )
    return queryset.order_by(
        in_force.desc(), _IS_LAW.desc(), is_new.desc(), weight, "pk"
    )


def _laws_first(queryset: QuerySet[Document]) -> QuerySet[Document]:
    """Order a backlog by use: rules before reports and news, then newest first."""
    return queryset.order_by(
        _IS_LAW.desc(),
        F("upload_year").desc(nulls_last=True),
        F("upload_month").desc(nulls_last=True),
        "-created_at",
    )


def read_scanned_documents(
    source=None, deadline: float | None = None
) -> tuple[int, int]:
    """Read documents without a text layer by OCR; return (read, failed).

    Each document is tried once: ``ocr_at`` is set even when no page has text.
    A failed download or read waits like a failed harvest download. ``deadline``
    stops new documents from starting; one that has started is finished.
    """
    if not ocr.is_available():
        logger.warning("Tesseract is not installed; scanned documents stay unread.")
        return 0, 0
    with ocr_run_lock() as acquired:
        if not acquired:
            logger.info("Another pass is reading scans; skipping this pass.")
            return 0, 0
        return _read_scanned_documents(source, deadline)


def _read_scanned_documents(
    source: Source | None, deadline: float | None
) -> tuple[int, int]:
    """Run only after acquiring the shared OCR-stage lock."""
    if deadline is None:
        deadline = time.monotonic() + settings.OCR_PASS_SECONDS

    scans = Document.objects.filter(
        doc_kind=Document.DocKind.FILE,
        extracted_markdown="",
        # Amharic documents are stored without text too, but were readable.
        english_extracted=True,
        ocr_at__isnull=True,
    ).filter(Q(next_fetch_at__isnull=True) | Q(next_fetch_at__lte=timezone.now()))
    if source is not None:
        scans = scans.filter(source=source)

    read = failed = 0
    http = build_requests_session()
    for document in _one_at_a_time(_laws_first(scans)):
        if time.monotonic() >= deadline:
            logger.info("OCR time budget reached; stopping pass.")
            break
        started = time.monotonic()
        label = document.title or document.filename
        try:
            time.sleep(INTER_REQUEST_DELAY)
            pdf_path = download_pdf_to_file(
                document.source_url, session=http, label=label
            )
            try:
                markdown_text = ocr.ocr_pdf(pdf_path, title=label)
            finally:
                _delete_temp_pdf(pdf_path)
        except (requests.RequestException, NotADocumentError):
            # The institution's site didn't serve it; the document is tried again later.
            logger.warning(
                "Failed to download scan %s", document.source_url, exc_info=True
            )
            _record_fetch_failure(document)
            failed += 1
            continue
        except Exception:
            logger.exception("Could not read scan %s", document.source_url)
            _record_fetch_failure(document)
            failed += 1
            continue

        result = persist_extracted_markdown(document, markdown_text)
        changes: dict[str, object] = {
            "ocr_at": timezone.now(),
            "fetch_failures": 0,
            "next_fetch_at": None,
        }
        if markdown_has_content(result.markdown):
            # Anything made from the document before had no text to go on.
            changes |= {"summary": None, "embedded": False}
        else:
            changes["extracted_markdown"] = ""
        Document.objects.filter(pk=document.pk).update(**changes)
        _merge_republished(document)
        read += 1
        logger.info(
            "Read scan %s: %d characters in %.0fs",
            document.source_url,
            len(result.markdown),
            time.monotonic() - started,
        )
    return read, failed


def embed_pending_documents(
    source=None, deadline: float | None = None, only: Collection[int] | None = None
) -> tuple[int, int]:
    """Embed harvested documents that have markdown but are not embedded.

    ``source`` optionally scopes the pass to one Source (used by ``sync_docs``
    when recording per-source run counts); None means all sources. ``deadline``
    shares one time budget across all source passes in a sync run. ``only`` limits
    the pass to these document ids.
    """
    with embedding_run_lock() as acquired:
        if not acquired:
            logger.info("Another embedding pass is active; skipping this pass.")
            return 0, 0
        return _embed_pending_documents(source, deadline, only)


def _one_at_a_time(queryset):
    """Yield the queryset's rows with one query per row, newest state first.

    Each row carries the full extracted text, so the backlog is never loaded
    at once. A server-side cursor (``.iterator()``) is not used either: these
    loops hold it across minutes of LLM calls, and a ``break`` leaves it for
    the garbage collector, which can close it in the middle of another query
    on the same connection and deadlock psycopg (seen in the test suite, Dec
    2026). Re-filtering per row also skips rows another pass finished
    meanwhile.
    """
    for pk in list(queryset.values_list("pk", flat=True)):
        row = queryset.filter(pk=pk).first()
        if row is not None:
            yield row


async def _embed_in_own_loop(doc, embed_pass: EmbedPass, per_vector: int) -> int:
    """Embed one document in this asyncio.run(), then close the Gemini client
    the loop opened: its pooled connections must not outlive the loop (#256)."""
    from core.embeddings import aclose_embeddings

    try:
        return await embed_document(
            doc, doc.extracted_markdown, embed_pass=embed_pass, per_vector=per_vector
        )
    finally:
        await aclose_embeddings()


def _embedding_queue(
    source, budget: int, only: Collection[int] | None = None
) -> Iterator[tuple[Document, int]]:
    """Yield documents to embed, each with how many passages share a vector.

    Documents without vectors come first, several passages to one vector unless all
    of them fit today's budget. When none is left, in any source, the documents that
    were embedded that way are redone passage by passage.
    """
    with_text = (
        # English-only extraction (#69, D4/D5): documents without English stay out
        # of the vector store for good.
        Document.objects.exclude(english_extracted=False)
        .exclude(extracted_markdown__isnull=True)
        .exclude(extracted_markdown="")
    )
    waiting = with_text.filter(embedded=False)
    rough = with_text.filter(embedded=True, rough_vectors=True)

    def in_order(queryset):
        if source is not None:
            queryset = queryset.filter(source=source)
        if only is not None:
            queryset = queryset.filter(pk__in=only)
        return _one_at_a_time(_short_laws_first(queryset))

    characters = waiting.aggregate(total=Sum(Length("extracted_markdown")))["total"]
    all_fit = (characters or 0) / NEW_CHARACTERS_PER_CHUNK <= budget
    for document in in_order(waiting):
        yield document, 1 if all_fit else ROUGH_CHUNKS_PER_VECTOR
    if not waiting.exists():
        for document in in_order(rough):
            yield document, 1


def _embed_pending_documents(
    source=None, deadline: float | None = None, only: Collection[int] | None = None
) -> tuple[int, int]:
    """Run only after acquiring the shared embedding-stage lock."""
    embed_ok = embed_err = 0
    embed_pass = EmbedPass.from_settings(deadline)

    queue = _embedding_queue(source, embed_pass.remaining_today(), only)
    for doc, per_vector in queue:
        if embed_pass.expired():
            logger.info("Embedding time budget reached; stopping pass.")
            break
        if embed_pass.remaining_today() <= 0:
            logger.info(
                "Daily embedding budget spent (%d vectors today); stopping pass.",
                embed_pass.used_today(),
            )
            break
        try:
            n = asyncio.run(_embed_in_own_loop(doc, embed_pass, per_vector))
            if n:
                logger.info("Embedded %s chunks: %s", n, doc.filename)
                embed_ok += 1
            else:
                Document.objects.filter(pk=doc.pk).update(english_extracted=False)
        except EmbeddingDeferred as exc:
            logger.info("Deferred %s: %s", doc.filename, exc)
        except EmbeddingTooLarge as exc:
            if doc.embedded:
                continue  # it keeps the vectors it has
            logger.error(
                "Error embedding %s: %s; raise EMBED_DAILY_CHUNK_BUDGET",
                doc.filename,
                exc,
            )
            embed_err += 1
        except DailyQuotaError:
            logger.warning(
                "Gemini daily quota reached after %d vectors today (budget %d); "
                "stopping.",
                embed_pass.used_today(),
                embed_pass.daily_budget,
            )
            break
        except Exception:
            logger.exception("Error embedding %s", doc.filename)
            embed_err += 1

    return embed_ok, embed_err


def summarize_pending_documents(source=None) -> tuple[int, int]:
    """Summarize documents with extracted markdown that still lack summaries.

    Deliberately independent of embedding status: the Gemini embed stage runs
    under a daily quota and can lag by weeks, and a summary only needs the
    markdown — gating on embedded=True starved the summary queue.

    ``source`` optionally scopes the pass to one Source (used by ``sync_docs``
    when recording per-source run counts); None means all sources.
    """
    from documents.services.summarizer import generate_summary

    summaries_created = summary_errors = 0

    queryset = (
        Document.objects.filter(summary__isnull=True)
        .exclude(extracted_markdown__isnull=True)
        .exclude(extracted_markdown="")
    )
    if source is not None:
        queryset = queryset.filter(source=source)
    for doc in _one_at_a_time(queryset.order_by("created_at")):
        try:
            summary = asyncio.run(generate_summary(doc.extracted_markdown))
        except ProviderAuthError:
            # An expired or invalid key fails every document identically;
            # stop instead of paying retries and backoff for each one.
            logger.error(
                "Every LLM provider rejected its key; stopping the summary pass. "
                "Renew GROQ_API_KEY / GOOGLE_API_KEY."
            )
            summary_errors += 1
            break
        except LLMUnavailableError as exc:
            logger.warning("No LLM provider available; stopping summary pass: %s", exc)
            summary_errors += 1
            break
        except Exception:
            logger.exception("Error generating summary for %s", doc.filename)
            summary_errors += 1
            continue
        if summary is None:
            summary_errors += 1
            continue
        # "" is final: the text says too little, and the document leaves the queue.
        Document.objects.filter(pk=doc.pk).update(summary=summary)
        summaries_created += bool(summary)

    return summaries_created, summary_errors
