from django.conf import settings
from langchain_community.document_loaders import TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_postgres import PGVectorStore
from sqlalchemy.exc import ProgrammingError

from core.embeddings import get_embeddings
from core.vector_store import get_pg_engine
from documents.models import Document

DATA_DIR = settings.BASE_DIR.parent / "data" / "extracted"


async def ingest_markdown_files():
    """Reads .md files, chunks them, and saves embeddings to pgvector."""

    pg_engine = get_pg_engine()

    try:
        pg_engine.init_vectorstore_table(
            "nbe_directives", vector_size=3072, overwrite_existing=False
        )
    except ProgrammingError:
        pass

    vector_store = await PGVectorStore.create(
        engine=pg_engine,
        table_name="nbe_directives",
        embedding_service=get_embeddings(),
    )

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100,
        separators=["\n\n", "\n", " ", ""],  # Respects markdown tables and paragraphs!
    )

    for md_file in DATA_DIR.glob("*.md"):
        filename = md_file.name

        if await Document.objects.filter(filename=filename, embedded=True).aexists():
            print(f"Skipping {filename}, already embedded.")
            continue

        print(f"Processing {filename}...")

        # TextLoader and split_documents are CPU/disk work — no network wait,
        # so sync is fine here. No benefit to awaiting these.
        loader = TextLoader(str(md_file), encoding="utf-8")
        docs = loader.load()
        chunks = text_splitter.split_documents(docs)

        for chunk in chunks:
            chunk.metadata["source"] = filename

        # aadd_documents calls Google's embedding API — releases the thread
        # while waiting for the response.
        await vector_store.aadd_documents(chunks)

        await Document.objects.acreate(
            filename=filename, extracted_text=docs[0].page_content, embedded=True
        )
        print(f"Successfully embedded {len(chunks)} chunks for {filename}.")
