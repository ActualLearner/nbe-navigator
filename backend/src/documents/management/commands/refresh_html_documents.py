from django.core.management.base import BaseCommand, CommandError

from documents.scraper_config import HTML_CONTENT_SEEDS
from documents.services.html_scraper import build_ad_hoc_html_seed, scrape_html_documents
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Refresh HTML-only NBE pages into HtmlDocument records."

    def add_arguments(self, parser):
        parser.add_argument("--url", action="append", dest="urls",
                            help="Optional page URL to scrape. May be repeated.")
        parser.add_argument("--category", dest="category",
                            help="Optional category label to use with a single ad-hoc URL.")

    def handle(self, *args, **options):
        urls = options.get("urls") or []
        category = options.get("category")

        if category and not urls:
            raise CommandError("--category can only be used together with --url")
        if len(urls) > 1 and category:
            raise CommandError("--category may only be used when refreshing a single ad-hoc URL")

        if len(urls) == 1:
            seeds = (build_ad_hoc_html_seed(urls[0], category=category),)
        elif urls:
            seeds = tuple(build_ad_hoc_html_seed(url) for url in urls)
        else:
            seeds = HTML_CONTENT_SEEDS

        summary = scrape_html_documents(seeds=seeds)
        logger.info(
            "Processed %d HTML pages (created=%d, updated=%d)",
            summary.pages_processed,
            summary.documents_created,
            summary.documents_updated,
        )

        if summary.errors:
            for error in summary.errors:
                logger.warning(error)
            raise CommandError(f"Completed with {len(summary.errors)} errors.")
