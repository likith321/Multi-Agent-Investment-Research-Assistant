"""Chroma vector store helpers for one pipeline run.
Each run gets a fresh collection and unique ids, and all chunks
go in with a single batch call so nothing leaks between tickers.
"""
import uuid

import chromadb


def create_run_collection(run_id: str):
    """Create a fresh, empty collection unique to this run."""
    client = chromadb.Client()
    return client.create_collection(name=f"filing_docs_{run_id}_{uuid.uuid4().hex[:8]}")


def store_chunks(collection, chunks, embeddings, sources):
    """Add all chunks in one batch call with unique ids."""
    ids = [uuid.uuid4().hex for _ in chunks]
    collection.add(
        documents=list(chunks),
        embeddings=[e.tolist() if hasattr(e, "tolist") else list(e) for e in embeddings],
        metadatas=[{"source": s} for s in sources],
        ids=ids,
    )
