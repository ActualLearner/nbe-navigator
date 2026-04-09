import asyncio
from django.core.management.base import BaseCommand
from documents.services.embedder import ingest_markdown_files


class Command(BaseCommand):
    help = "Ingests extracted markdown files into the pgvector database."

    def handle(self, *args, **kwargs):
        self.stdout.write("Starting ingestion process...")
        asyncio.run(ingest_markdown_files())
        self.stdout.write(self.style.SUCCESS("Ingestion complete!"))
