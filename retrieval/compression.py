"""Trims ranked chunks to fit a character budget.
Keeps the best-ranked chunks first (never blindly the first three).
"""
MAX_CHARS = 4000


def compress_context(ranked_docs, max_chars: int = MAX_CHARS):
    """Join top-ranked chunks until the budget runs out; returns text + kept docs."""
    kept, total = [], 0
    for doc in ranked_docs:
        size = len(doc["text"])
        if kept and total + size > max_chars:
            break  # budget spent; lower-ranked chunks are dropped
        kept.append(doc)
        total += size
    return "\n\n".join(d["text"] for d in kept), kept
