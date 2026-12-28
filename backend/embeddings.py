"""bge-small embeddings through fastembed (loaded lazily to keep startup light)."""

from __future__ import annotations

import threading
from functools import lru_cache

MODEL_NAME = "BAAI/bge-small-en-v1.5"

_model_lock = threading.Lock()


@lru_cache(maxsize=1)
def _get_model():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=MODEL_NAME)


def embed_passages(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    with _model_lock:
        model = _get_model()
        return [vector.tolist() for vector in model.passage_embed(texts)]


def embed_query(question: str) -> list[float]:
    with _model_lock:
        model = _get_model()
        vectors = list(model.query_embed([question]))
    if not vectors:
        raise RuntimeError("Embedding model returned no query vector.")
    return vectors[0].tolist()
