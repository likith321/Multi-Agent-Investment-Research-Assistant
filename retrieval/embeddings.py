"""Lazy embedding model for the retrieval pipeline.
Loads BAAI/bge-small-en-v1.5 only on first use so plain imports stay fast.
"""
_model = None


def get_model():
    """Load and cache the embedding model on first call."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer("BAAI/bge-small-en-v1.5")
    return _model


def create_embeddings(chunks):
    """Embed a list of text chunks."""
    return get_model().encode(chunks)


def embed_query(query: str):
    """Embed a single search query."""
    return get_model().encode(query)
