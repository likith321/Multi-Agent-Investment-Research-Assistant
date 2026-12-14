"""Tests the retrieval pipeline pieces on a small fixed text (no downloads).
Uses tiny fake embeddings so no model weights are needed.
"""
from retrieval.chunking import chunk_text, chunk_with_sources
from retrieval.compression import compress_context
from retrieval.hybrid_search import bm25_search, dedupe_docs

FIXED_TEXT = ("Risk factor one: chip demand is cyclical. " * 60
              + "Growth driver: data center revenue rose sharply. " * 60)


def test_chunks_keep_sources():
    """Every chunk is tagged so the report can cite it."""
    chunks = chunk_with_sources(FIXED_TEXT, "10-K TEST")
    assert len(chunks) >= 2
    assert all(c["source"].startswith("10-K TEST, chunk") for c in chunks)


def test_dedupe_and_bm25_rank_growth_first():
    """Duplicates collapse to one; the growth chunk outranks the risk chunk."""
    chunks = chunk_with_sources(FIXED_TEXT, "10-K TEST")
    doubled = chunks + chunks  # simulate dense + BM25 returning the same hits
    assert len(dedupe_docs(doubled)) == len(chunks)
    top = bm25_search(chunks, "data center revenue growth", n_results=2)
    assert "Growth driver" in top[0]["text"]


def test_compression_respects_budget():
    """Top-ranked chunks are kept until the character budget runs out."""
    chunks = chunk_with_sources(FIXED_TEXT, "10-K TEST")
    text, kept = compress_context(chunks, max_chars=600)
    assert len(text) <= 600 + len(chunks[0]["text"])  # at most one chunk over is impossible
    assert len(text) <= 600 or len(kept) == 1  # tiny budget still keeps the best chunk
    assert chunk_text("") == []  # empty filing never produces phantom chunks
