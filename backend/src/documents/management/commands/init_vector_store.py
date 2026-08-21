import asyncio
import logging

from core.vector_store import get_vector_provider
from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Create the pgvector embeddings table if it does not already exist."

    def handle(self, *args, **options):
        logger.info("Initialising vector store table...")
        asyncio.run(get_vector_provider().ensure_table())
        logger.info("Vector store table ready.")
