import os

from langchain_google_genai import GoogleGenerativeAIEmbeddings

_embeddings = None


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    global _embeddings
    if _embeddings is None:
        model = os.environ.get("EMBEDDINGS_MODEL")
        if not model:
            raise ValueError("EMBEDDINGS_MODEL environment variable not set")
        _embeddings = GoogleGenerativeAIEmbeddings(model=model)
    return _embeddings
