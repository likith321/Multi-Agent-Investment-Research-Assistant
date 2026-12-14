"""Optional Cohere reranking for retrieved chunks.
Without COHERE_API_KEY it simply keeps the fused ranking order,
so the pipeline works fully offline except for the LLM.
"""
import os

from dotenv import load_dotenv

load_dotenv()

TOP_N = 5


def rerank(query: str, docs):
    """Rerank chunk dicts with Cohere, or keep input order when no key is set."""
    if not docs:
        return []
    if not os.getenv("COHERE_API_KEY"):
        return docs[:TOP_N]  # no key: trust the fused dense+BM25 order
    try:
        import cohere

        response = cohere.Client(os.getenv("COHERE_API_KEY")).rerank(
            query=query, documents=[d["text"] for d in docs], top_n=min(TOP_N, len(docs)),
            model="rerank-english-v3.0",
        )
        return [docs[item.index] for item in response.results]
    except Exception:
        return docs[:TOP_N]  # reranker failed: fall back instead of crashing
