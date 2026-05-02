import asyncio

from django.core.management.base import BaseCommand

from core.vector_store import init_vector_table


class Command(BaseCommand):
    help = "Create the pgvector embeddings table if it does not already exist."

    def handle(self, *args, **options):
        self.stdout.write("Initialising vector store table...")
        asyncio.run(init_vector_table())
        self.stdout.write(self.style.SUCCESS("Vector store table ready."))
