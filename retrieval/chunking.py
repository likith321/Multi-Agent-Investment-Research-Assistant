"""Splits filing text into overlapping chunks, keeping each chunk's source.
Pure Python (no extra framework) so the pipeline stays easy to follow.
"""
CHUNK_SIZE = 500
CHUNK_OVERLAP = 100


def chunk_text(text: str):
    """Split text into overlapping plain-string chunks."""
    words = text.split()
    chunks, start = [], 0
    while start < len(words):
        chunks.append(" ".join(words[start:start + CHUNK_SIZE]))
        if start + CHUNK_SIZE >= len(words):
            break
        start += CHUNK_SIZE - CHUNK_OVERLAP  # overlap keeps split sentences readable
    return [c for c in chunks if c.strip()]


def chunk_with_sources(text: str, source_label: str):
    """Split text and tag every chunk, e.g. '10-K Risk Factors, chunk 4'."""
    return [{"text": chunk, "source": f"{source_label}, chunk {i}"}
            for i, chunk in enumerate(chunk_text(text))]
