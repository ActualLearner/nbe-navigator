from __future__ import annotations

import logging
import hashlib
from dataclasses import dataclass, field
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup, Tag
from django.utils.text import slugify

from documents.models import HtmlDocument
from documents.scraper_config import HTML_CONTENT_SEEDS, HtmlSeed
from documents.services.pdf_harvester import DEFAULT_TIMEOUT_SECONDS, build_requests_session

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class HtmlScrapeSummary:
    pages_processed: int = 0
    documents_created: int = 0
    documents_updated: int = 0
    errors: list[str] = field(default_factory=list)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _fallback_markdownify(node: Tag) -> str:
    lines: list[str] = []
    for child in node.find_all(["h1","h2","h3","h4","h5","h6","p","li","blockquote","pre"]):
        text = " ".join(child.get_text(" ", strip=True).split())
        if not text:
            continue
        if child.name and child.name.startswith("h"):
            level = int(child.name[1])
            lines.append(f"{'#' * level} {text}")
        elif child.name == "li":
            lines.append(f"- {text}")
        elif child.name == "blockquote":
            lines.append(f"> {text}")
        elif child.name == "pre":
            lines.append(f"```\n{text}\n```")
        else:
            lines.append(text)
    return "\n\n".join(lines).strip()


def to_markdown(node: Tag) -> str:
    html = str(node)
    try:
        from markdownify import markdownify
    except ImportError:
        return _fallback_markdownify(node)

    markdown = markdownify(html, heading_style="ATX", bullets="-", strip=["script", "style"])
    return "\n".join(line.rstrip() for line in markdown.splitlines()).strip()


def extract_primary_content(soup: BeautifulSoup) -> Tag:
    for selector in ("article", "main", '[role="main"]', ".entry-content", ".post-content"):
        node = soup.select_one(selector)
        if isinstance(node, Tag):
            return node
    if isinstance(soup.body, Tag):
        return soup.body
    raise ValueError("Could not find a main content node")


def clean_content_node(node: Tag) -> Tag:
    for selector in ("nav","footer","header","aside",".menu",".navigation",
                     ".site-header",".site-footer",".widget-area",".breadcrumbs"):
        for child in node.select(selector):
            child.decompose()
    for child in node.find_all(["script", "style", "noscript", "form"]):
        child.decompose()
    return node


def extract_title(soup: BeautifulSoup, fallback: str) -> str:
    for selector in ("h1", "title"):
        node = soup.select_one(selector)
        if node:
            text = " ".join(node.get_text(" ", strip=True).split())
            if text:
                return text
    return fallback


def scrape_html_seed(
    seed: HtmlSeed,
    *,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[HtmlDocument, bool, bool]:
    http = session or build_requests_session()
    response = http.get(seed.url, timeout=timeout)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    content_node = clean_content_node(extract_primary_content(soup))
    title = extract_title(soup, seed.title)
    markdown = to_markdown(content_node)
    content_hash = sha256_text(markdown)

    document, created = HtmlDocument.objects.get_or_create(
        source_url=seed.url,
        defaults={
            "title": title,
            "category": seed.category,
            "content_markdown": markdown,
            "content_hash": content_hash,
        },
    )

    if created:
        return document, True, False

    updates: list[str] = []
    if document.title != title:
        document.title = title
        updates.append("title")
    if document.category != seed.category:
        document.category = seed.category
        updates.append("category")
    if document.content_hash != content_hash:
        document.content_markdown = markdown
        document.content_hash = content_hash
        document.embedded = False
        updates.extend(["content_markdown", "content_hash", "embedded"])

    if updates:
        document.save(update_fields=list(dict.fromkeys([*updates, "last_synced_at"])))
        return document, False, True

    document.save(update_fields=["last_synced_at"])
    return document, False, False


def scrape_html_documents(
    *,
    seeds: tuple[HtmlSeed, ...] = HTML_CONTENT_SEEDS,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> HtmlScrapeSummary:
    http = session or build_requests_session()
    summary = HtmlScrapeSummary()

    for seed in seeds:
        logger.info("Scraping HTML seed %s (%s)", seed.category, seed.url)
        try:
            _, created, updated = scrape_html_seed(seed, session=http, timeout=timeout)
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Failed to scrape HTML seed %s", seed.url, exc_info=True)
            summary.errors.append(f"{seed.url}: {exc}")
            continue

        summary.pages_processed += 1
        if created:
            summary.documents_created += 1
        elif updated:
            summary.documents_updated += 1

    return summary


def build_ad_hoc_html_seed(url: str, *, category: str | None = None) -> HtmlSeed:
    label = category or slugify(urlparse(url).path.strip("/")) or "html-page"
    title = category or label.replace("-", " ").title()
    return HtmlSeed(category=category or title, title=title, url=url)
