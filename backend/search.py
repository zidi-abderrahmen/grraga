"""Fetch limited text files, build a chunk index, and search it by embedding."""

from __future__ import annotations

import math
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from .chunking import (
    BINARY_EXTENSIONS,
    MAX_CHUNKS,
    MAX_FILE_SIZE_BYTES,
    MAX_TOTAL_FILE_BYTES,
    Chunk,
    chunk_text,
)
from .repo import GitHubAPIError, RepoError, _request_json, list_repo_files, parse_repo_url

MAX_QUESTION_LENGTH = 500
TOP_K_DEFAULT = 5
TOP_K_MAX = 10
REQUEST_TIMEOUT_SECONDS = 15
MAX_CACHED_REPOS = 1


class SearchInputError(RepoError):
    status_code = 400


class EmbeddingError(RepoError):
    status_code = 502


@dataclass
class RepoIndex:
    owner: str
    repo: str
    default_branch: str
    file_count: int
    chunks: list[Chunk]
    vectors: list[list[float]]
    warnings: list[str] = field(default_factory=list)


def validate_question(question: str) -> str:
    if not isinstance(question, str):
        raise SearchInputError("Question must be text.")
    cleaned = question.strip()
    if not cleaned:
        raise SearchInputError("Enter a question.")
    if len(cleaned) > MAX_QUESTION_LENGTH:
        raise SearchInputError(
            f"Question must be {MAX_QUESTION_LENGTH} characters or fewer."
        )
    return cleaned


def validate_top_k(top_k: int) -> int:
    if not isinstance(top_k, int) or top_k < 1 or top_k > TOP_K_MAX:
        raise SearchInputError(f"top_k must be between 1 and {TOP_K_MAX}.")
    return top_k


def _request_bytes(url: str) -> bytes | None:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "github-repo-rag-assistant"},
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return response.read(MAX_FILE_SIZE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        if exc.code in {403, 429}:
            raise GitHubAPIError(
                "GitHub file download was rate limited. Try again later."
            ) from exc
        raise GitHubAPIError(f"Could not download file (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GitHubAPIError("Could not download file from GitHub.") from exc


def fetch_text_files(
    owner: str,
    repo: str,
    branch: str,
    files: list[dict[str, Any]],
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    warnings: list[str] | None = None,
) -> list[tuple[str, str]]:
    """Download small text files from raw.githubusercontent.com, within limits."""
    texts: list[tuple[str, str]] = []
    total_bytes = 0
    quoted_branch = urllib.parse.quote(branch, safe="/")
    binary_paths: list[str] = []

    def warn(message: str) -> None:
        if warnings is not None:
            warnings.append(message)

    for entry in files:
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        if not isinstance(path, str) or not path:
            continue
        size = entry.get("size", 0)
        if not isinstance(size, int) or size <= 0:
            warn(f"Skipped {path}: empty or missing file size.")
            continue
        _, extension = os.path.splitext(path.lower())
        if extension in BINARY_EXTENSIONS:
            binary_paths.append(path)
            continue
        if size > MAX_FILE_SIZE_BYTES:
            warn(
                f"Skipped {path}: file is {size} bytes "
                f"(limit {MAX_FILE_SIZE_BYTES})."
            )
            continue
        if total_bytes + size > MAX_TOTAL_FILE_BYTES:
            warn(
                f"Skipped {path}: total text limit "
                f"({MAX_TOTAL_FILE_BYTES} bytes) reached."
            )
            continue

        quoted_path = urllib.parse.quote(path, safe="/")
        url = (
            f"https://raw.githubusercontent.com/{owner}/{repo}/"
            f"{quoted_branch}/{quoted_path}"
        )
        data = fetch_bytes(url)
        if data is None:
            warn(f"Skipped {path}: file could not be downloaded.")
            continue
        if len(data) > MAX_FILE_SIZE_BYTES:
            warn(
                f"Skipped {path}: file is {len(data)} bytes "
                f"(limit {MAX_FILE_SIZE_BYTES})."
            )
            continue
        if total_bytes + len(data) > MAX_TOTAL_FILE_BYTES:
            warn(
                f"Skipped {path}: total text limit "
                f"({MAX_TOTAL_FILE_BYTES} bytes) reached."
            )
            continue
        if b"\x00" in data:
            warn(f"Skipped {path}: binary content.")
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            warn(f"Skipped {path}: not valid UTF-8 text.")
            continue
        if not text.strip():
            warn(f"Skipped {path}: empty file.")
            continue

        total_bytes += len(data)
        texts.append((path, text))

    if binary_paths:
        shown = ", ".join(binary_paths[:10])
        more = len(binary_paths) - 10
        suffix = f", plus {more} more" if more > 0 else ""
        warn(f"Skipped {len(binary_paths)} binary files (not indexed): {shown}{suffix}.")
    return texts


def build_index(
    repo_url: str,
    fetch_json: Callable[[str], dict[str, Any]] = _request_json,
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    embed_passages: Callable[[list[str]], list[list[float]]] | None = None,
    chunk_lines: int = 40,
    max_chunks: int = MAX_CHUNKS,
) -> RepoIndex:
    warnings: list[str] = []
    listing = list_repo_files(repo_url, fetch_json=fetch_json)
    files = fetch_text_files(
        listing["owner"],
        listing["repo"],
        listing["default_branch"],
        listing["files"],
        fetch_bytes=fetch_bytes,
        warnings=warnings,
    )

    chunks: list[Chunk] = []
    for path, text in files:
        file_chunks = chunk_text(
            path, text, chunk_lines=chunk_lines, max_chunks=None
        )
        remaining = max_chunks - len(chunks)
        if remaining <= 0:
            warnings.append(
                f"Skipped {path}: chunk limit ({max_chunks} chunks) reached."
            )
            continue
        if len(file_chunks) > remaining:
            chunks.extend(file_chunks[:remaining])
            warnings.append(
                f"Partially indexed {path}: chunk limit ({max_chunks} chunks) reached."
            )
        else:
            chunks.extend(file_chunks)

    if embed_passages is None:
        from .embeddings import embed_passages as default_embed_passages

        embed_passages = default_embed_passages

    try:
        vectors = embed_passages([chunk.text for chunk in chunks]) if chunks else []
    except Exception as exc:  # fastembed/onnx runtime failures
        raise EmbeddingError("Could not create embeddings for this repository.") from exc

    if len(vectors) != len(chunks):
        raise EmbeddingError("Embedding count did not match chunk count.")

    return RepoIndex(
        owner=listing["owner"],
        repo=listing["repo"],
        default_branch=listing["default_branch"],
        file_count=listing["file_count"],
        chunks=chunks,
        vectors=vectors,
        warnings=warnings,
    )


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = math.fsum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(math.fsum(x * x for x in a))
    norm_b = math.sqrt(math.fsum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def search_index(
    index: RepoIndex,
    question: str,
    top_k: int = TOP_K_DEFAULT,
    embed_query: Callable[[str], list[float]] | None = None,
) -> list[dict[str, Any]]:
    cleaned = validate_question(question)
    validate_top_k(top_k)
    if not index.chunks:
        return []

    if embed_query is None:
        from .embeddings import embed_query as default_embed_query

        embed_query = default_embed_query

    try:
        query_vector = embed_query(cleaned)
    except Exception as exc:
        raise EmbeddingError("Could not embed the question.") from exc

    scored = [
        {
            "path": chunk.path,
            "start_line": chunk.start_line,
            "end_line": chunk.end_line,
            "score": cosine_similarity(query_vector, vector),
            "text": chunk.text,
        }
        for chunk, vector in zip(index.chunks, index.vectors)
    ]
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]


_index_cache: dict[str, RepoIndex] = {}
_cache_lock = threading.Lock()


def clear_index_cache() -> None:
    with _cache_lock:
        _index_cache.clear()


def get_index(
    repo_url: str,
    fetch_json: Callable[[str], dict[str, Any]] = _request_json,
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    embed_passages: Callable[[list[str]], list[list[float]]] | None = None,
) -> RepoIndex:
    owner, repo = parse_repo_url(repo_url)
    key = f"{owner.lower()}/{repo.lower()}"
    with _cache_lock:
        cached = _index_cache.get(key)
        if cached is not None:
            return cached

    index = build_index(
        repo_url,
        fetch_json=fetch_json,
        fetch_bytes=fetch_bytes,
        embed_passages=embed_passages,
    )
    with _cache_lock:
        if len(_index_cache) >= MAX_CACHED_REPOS:
            _index_cache.clear()
        _index_cache[key] = index
    return index


def search_repo(
    repo_url: str,
    question: str,
    top_k: int = TOP_K_DEFAULT,
    fetch_json: Callable[[str], dict[str, Any]] = _request_json,
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    embed_passages: Callable[[list[str]], list[list[float]]] | None = None,
    embed_query: Callable[[str], list[float]] | None = None,
) -> dict[str, Any]:
    cleaned = validate_question(question)
    validate_top_k(top_k)
    index = get_index(
        repo_url,
        fetch_json=fetch_json,
        fetch_bytes=fetch_bytes,
        embed_passages=embed_passages,
    )
    results = search_index(index, cleaned, top_k=top_k, embed_query=embed_query)
    return {
        "owner": index.owner,
        "repo": index.repo,
        "default_branch": index.default_branch,
        "file_count": index.file_count,
        "chunk_count": len(index.chunks),
        "warnings": index.warnings,
        "results": results,
    }
