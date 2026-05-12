import asyncio
import logging

from django.core.management.base import BaseCommand
from documents.services.embedder import ingest_markdown_files

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Ingests extracted markdown files into the pgvector database."

    def handle(self, *args, **kwargs):
        logger.info("Starting ingestion process...")
        asyncio.run(ingest_markdown_files())
        logger.info("Ingestion complete")
