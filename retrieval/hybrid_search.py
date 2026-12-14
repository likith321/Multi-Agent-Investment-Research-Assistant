"""Dense (vector) + sparse (BM25) search over filing chunks.
Both searches return chunk dicts {text, source} so sources survive ranking.
"""
from rank_bm25 import BM25Okapi


def dense_search(collection, query_embedding, chunks_with_sources, n_results: int = 5):
    """Search the vector store and reattach each hit's source label."""
    results = collection.query(query_embeddings=[query_embedding.tolist()], n_results=n_results)
    by_text = {c["text"]: c["source"] for c in chunks_with_sources}
    return [{"text": doc, "source": by_text.get(doc, "filing")}
            for doc in results["documents"][0]]


def bm25_search(chunks_with_sources, query: str, n_results: int = 5):
    """Keyword search that scores chunks by matching query words."""
    tokenized = [c["text"].lower().split() for c in chunks_with_sources]
    scores = BM25Okapi(tokenized).get_scores(query.lower().split())
    ranked = sorted(zip(chunks_with_sources, scores), key=lambda pair: pair[1], reverse=True)
    return [chunk for chunk, _ in ranked[:n_results]]


def dedupe_docs(docs):
    """Drop exact-duplicate chunks keeping the first (best-ranked) copy."""
    seen, unique = set(), []
    for doc in docs:
        key = doc["text"].strip().lower()  # case/whitespace-insensitive match
        if key not in seen:
            seen.add(key)
            unique.append(doc)
    return unique
