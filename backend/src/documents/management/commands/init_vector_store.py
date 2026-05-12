import asyncio
import logging

from django.core.management.base import BaseCommand

from core.vector_store import init_vector_table

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Create the pgvector embeddings table if it does not already exist."

    def handle(self, *args, **options):
        logger.info("Initialising vector store table...")
        asyncio.run(init_vector_table())
        logger.info("Vector store table ready.")
