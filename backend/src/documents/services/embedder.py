import os
from pathlib import Path
from django.conf import settings
from documents.models import Document
from langchain_community.document_loaders import TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_postgres import PGVector

DATA_DIR = settings.BASE_DIR.parent / "data" / "extracted_md"


def ingest_markdown_files():
    """Reads .md files, chunks them, and saves embeddings to pgvector."""

    embeddings = GoogleGenerativeAIEmbeddings(model="models/embedding-001")

    connection = os.environ.get("DATABASE_URL")
    vector_store = PGVector(
        embeddings=embeddings,
        collection_name="nbe_directives",
        connection=connection,
        use_jsonb=True,
    )

    # Setup the text splitter (chunking by paragraphs, then sentences)
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100,
        separators=["\n\n", "\n", " ", ""],  # Respects markdown tables and paragraphs!
    )

    # Process each Markdown file
    for md_file in DATA_DIR.glob("*.md"):
        filename = md_file.name

        # Check if we already embedded this file (Idempotency!)
        if Document.objects.filter(filename=filename, embedded=True).exists():
            print(f"Skipping {filename}, already embedded.")
            continue

        print(f"Processing {filename}...")

        # Load and split
        loader = TextLoader(str(md_file), encoding="utf-8")
        docs = loader.load()
        chunks = text_splitter.split_documents(docs)

        # Add metadata so the AI knows which file this chunk came from
        for chunk in chunks:
            chunk.metadata["source"] = filename

        # Save vectors to PostgreSQL
        vector_store.add_documents(chunks)

        # Mark as completed in Django
        Document.objects.create(
            filename=filename, extracted_text=docs[0].page_content, embedded=True
        )
        print(f"Successfully embedded {len(chunks)} chunks for {filename}.")
