"""One-shot retrieval over the 10-K filing: chunk, hybrid search, rerank, compress.
Merges dense + BM25 hits, dedupes them, fuses the ranks, then reranks.
Returns context text plus source-tagged passages for citations.
"""
from retrieval.chunking import chunk_with_sources
from retrieval.compression import compress_context
from retrieval.embeddings import create_embeddings, embed_query
from retrieval.hybrid_search import bm25_search, dedupe_docs, dense_search
from retrieval.reranker import rerank
from retrieval.vectorstore import create_run_collection, store_chunks
from tools.filing_tools import fetch_filing_text


def _fuse_ranks(dense_hits, bm25_hits):
    """Merge both hit lists, dedupe, and fuse ranks: high in either list floats up."""
    fused = {}
    for rank, doc in enumerate(dedupe_docs(dense_hits) + dedupe_docs(bm25_hits)):
        key = doc["text"].strip().lower()
        fused.setdefault(key, {"doc": doc, "score": 0.0})
        fused[key]["score"] += 1.0 / (60 + rank)  # 60 dampens rank gaps
    return [v["doc"] for v in sorted(fused.values(), key=lambda v: v["score"], reverse=True)]


def retrieve_context(ticker: str, query: str, run_id: str = "local"):
    """Run the full retrieval pipeline for one ticker and query."""
    filing = fetch_filing_text(ticker)
    if not filing["text"]:
        return {"context": "", "passages": [], "filing_date": filing.get("filing_date", ""),
                "filing_downloaded_at": filing.get("filing_downloaded_at", ""),
                "warning": filing["warning"] or "No filing text available."}

    chunks = chunk_with_sources(filing["text"], filing["label"] or f"10-K {ticker}")
    if not chunks:
        return {"context": "", "passages": [], "filing_date": filing.get("filing_date", ""),
                "filing_downloaded_at": filing.get("filing_downloaded_at", ""), "warning": "Filing produced no chunks."}

    collection = create_run_collection(run_id)  # fresh per run: no cross-ticker leakage
    store_chunks(collection, [c["text"] for c in chunks], create_embeddings([c["text"] for c in chunks]),
                 [c["source"] for c in chunks])

    dense_hits = dense_search(collection, embed_query(query), chunks)
    bm25_hits = bm25_search(chunks, query)
    reranked = rerank(query, _fuse_ranks(dense_hits, bm25_hits))
    context, kept = compress_context(reranked)
    return {"context": context, "passages": kept,
            "filing_date": filing.get("filing_date", ""),
            "filing_downloaded_at": filing.get("filing_downloaded_at", ""), "warning": filing["warning"]}
