"""HTML page harvesting for ``doc_kind=html_page`` documents (#70, D3).

Fetches a configured informational page, converts it to clean markdown with
trafilatura (nav/headers/footers/sidebars stripped), and stores the SHA-256
of the extracted markdown on the Document row. A re-harvest re-embeds only
when that hash changes; everything here is fail-safe — a broken page records
an error and never aborts the run.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Final

import requests
import trafilatura

from documents.connectors.base import DEFAULT_TIMEOUT_SECONDS
from documents.models import Document
from documents.services.html_to_markdown import html_to_markdown
from documents.services.language_filter import filter_english_blocks

logger = logging.getLogger(__name__)

# Below this the extraction is considered a boilerplate-only miss (nav shell,
# cookie wall) rather than real content — skip the page instead of indexing
# noise. Above MAX we truncate so a runaway page cannot blow up chunking.
MIN_EXTRACT_CHARS: Final = 200
MAX_EXTRACT_CHARS: Final = 500_000


def fetch_page_html(
    url: str,
    *,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> str:
    http = session or requests.Session()
    response = http.get(url, timeout=timeout)
    response.raise_for_status()
    return response.text


def extract_markdown(html: str) -> str | None:
    """Convert page HTML to clean markdown, or None when no real content."""
    clean_html = None
    try:
        clean_html = trafilatura.extract(
            html,
            output_format="xml",
            include_links=True,
            include_formatting=True,
            include_tables=True,
        )
    except Exception:
        clean_html = None

    # If Trafilatura extracted nothing the page is boilerplate-only (nav shell,
    # cookie wall). Per D3 (v2-decisions.md:33-40) we reject it outright — the
    # raw-HTML fallback that was here previously would index navigation menus
    # and cookie banners, poisoning retrieval.
    if not clean_html:
        return None

    markdown_text = None
    try:
        markdown_text = html_to_markdown(clean_html)
    except Exception:
        logger.warning(
            "html_to_markdown conversion on cleaned XML failed", exc_info=True
        )

    if not markdown_text:
        return None
    markdown_text = markdown_text.strip()
    if len(markdown_text) < MIN_EXTRACT_CHARS:
        return None
    return markdown_text[:MAX_EXTRACT_CHARS]


def content_hash(markdown_text: str) -> str:
    return hashlib.sha256(markdown_text.encode("utf-8")).hexdigest()


def harvest_html_page(
    document: Document,
    *,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[str, str | None]:
    """Fetch, extract, and hash-short-circuit one HTML page.

    Returns ``(status, error)`` where status is one of:

    - ``"updated"``   — new or changed content persisted; ``embedded`` reset
      so the embed stage re-embeds (embed_document's upsert clears old chunks).
    - ``"unchanged"`` — hash matches; nothing was touched.
    - ``"skipped"``   — extraction yielded too little text; page left as-is.
    - ``"error"``     — fetch failed; page left as-is.
    """
    url = document.source_url
    try:
        html = fetch_page_html(url, session=session, timeout=timeout)
    except requests.RequestException as exc:
        logger.warning("Failed to fetch %s", url, exc_info=True)
        return "error", f"{url}: {exc}"

    markdown_text = extract_markdown(html)
    if markdown_text is None:
        logger.warning("Skipping %s: extraction too short or empty", url)
        return "skipped", f"{url}: extraction too short"

    # English-only extraction (#69, D4/D5): hash the filtered text so the
    # content hash always matches what lands in extracted_markdown. The
    # persist step re-runs the same deterministic filter.
    filtered_markdown = filter_english_blocks(markdown_text).markdown
    new_hash = content_hash(filtered_markdown)
    if document.content_hash == new_hash:
        return "unchanged", None

    from documents.services.etl import persist_extracted_markdown

    # Capture embedded flag before we reset it — True means this is a genuine
    # re-index of previously-indexed content (watchers should be notified).
    was_embedded = bool(document.embedded)

    persist_extracted_markdown(document, markdown_text)
    Document.objects.filter(pk=document.pk).update(
        content_hash=new_hash, embedded=False
    )

    # Wire watchlist update alerts (#188): fire UPDATED_IN_SOURCE only for
    # documents that were already embedded (genuine content changes visible to
    # users). Newly-registered pages already fire NEW_IN_SOURCE via
    # _record_alert_event in etl.py; we must not double-fire for them.
    # D3 (v2-decisions.md:40) bans hash-change *email* alerts; in-app watchlist
    # deliveries for UPDATED_IN_SOURCE are the approved alternative.
    if was_embedded:
        try:
            from alerts.services.events import record_document_update_event

            record_document_update_event(document, content_hash=new_hash)
        except Exception:
            logger.warning(
                "Update alert event failed for %s", document.source_url, exc_info=True
            )

    return "updated", None
