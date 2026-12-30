"""bge-small embeddings through fastembed (model cache downloaded at build time)."""

from __future__ import annotations

import os
import threading
from functools import lru_cache
from pathlib import Path

MODEL_NAME = "BAAI/bge-small-en-v1.5"
MODEL_CACHE_DIR = Path(
    os.environ.get(
        "FASTEMBED_CACHE_DIR",
        Path(__file__).resolve().parent.parent / ".cache" / "fastembed",
    )
)

_model_lock = threading.Lock()


@lru_cache(maxsize=1)
def _get_model():
    from fastembed import TextEmbedding

    MODEL_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return TextEmbedding(model_name=MODEL_NAME, cache_dir=str(MODEL_CACHE_DIR))


def download_model() -> None:
    """Download and warm the embedding model so runtime does not fetch it."""
    with _model_lock:
        model = _get_model()
        list(model.passage_embed(["warmup"]))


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
