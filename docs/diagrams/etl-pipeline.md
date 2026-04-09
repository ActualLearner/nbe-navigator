# ETL Pipeline Diagram

The Extract → Transform → Load pipeline that turns raw NBE PDFs into searchable vector embeddings.

```mermaid
flowchart TD
    A([📄 Raw NBE PDF]) --> B

    subgraph Extract ["Extract — extractor.py"]
        B[pdfplumber reads PDF] --> C{Contains tables?}
        C -- Yes --> D[Format tables as Markdown]
        C -- No --> E[Extract plain text]
        D --> F[Clean & normalise text]
        E --> F
    end

    F --> G

    subgraph Transform ["Transform — embedder.py"]
        G[RecursiveCharacterTextSplitter\nchunks Markdown] --> H[Google Gemini API\ngenerates embeddings]
    end

    H --> I

    subgraph Load ["Load — pgvector"]
        I[Store chunk text\n+ embedding vector\nin VectorChunk table]
        J[Store directive metadata\nin Document table]
    end

    G --> J

    style Extract fill:#1e3a5f,stroke:#4a90d9,color:#fff
    style Transform fill:#1e3a5f,stroke:#4a90d9,color:#fff
    style Load fill:#1e3a5f,stroke:#4a90d9,color:#fff
```

## Trigger Methods

| Method                     | Command                             | When to use                                       |
| -------------------------- | ----------------------------------- | ------------------------------------------------- |
| Manual extraction          | `manage.py shell` → `extract_all()` | After dropping new PDFs into `data/pdfs/`         |
| Manual ingestion           | `manage.py ingest_docs`             | After extraction, to embed and load into pgvector |
| Scheduled sync _(Phase 2)_ | Celery Beat (nightly)               | Automatic — crawls NBE website for new directives |
| On-demand sync _(Phase 2)_ | `manage.py sync_nbe_docs`           | Force a sync outside the schedule                 |
