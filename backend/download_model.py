"""Build-time entry point: download the embedding model into the project cache."""

from .embeddings import MODEL_CACHE_DIR, MODEL_NAME, download_model

if __name__ == "__main__":
    download_model()
    print(f"Embedding model {MODEL_NAME} ready in {MODEL_CACHE_DIR}")
