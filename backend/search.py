"""Fetch limited text files, build a chunk index, and search it by embedding."""

from __future__ import annotations

import gzip
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

from .chunking import (
    BINARY_EXTENSIONS,
    CHUNKING_MODES,
    MAX_CHUNKS,
    MAX_FILE_SIZE_BYTES,
    MAX_TOTAL_FILE_BYTES,
    Chunk,
    chunk_text,
    chunk_text_code_aware,
)
from .repo import (
    GitHubAPIError,
    RepoError,
    _github_headers,
    _request_json,
    get_latest_commit_sha,
    list_repo_files,
    parse_repo_url,
)

MAX_QUESTION_LENGTH = 500
TOP_K_DEFAULT = 5
TOP_K_MAX = 10
REQUEST_TIMEOUT_SECONDS = 15
MAX_CACHED_REPOS = 4
EMBED_BATCH_SIZE = 16
DEFAULT_INDEX_DIR = Path(__file__).resolve().parent.parent / ".cache" / "indexes"
PREBUILT_INDEX_DIR = Path(__file__).resolve().parent / "prebuilt_indexes"


class SearchInputError(RepoError):
    status_code = 400


class EmbeddingError(RepoError):
    status_code = 502


class RepoTooManyChunks(RepoError):
    status_code = 413


def _emit_progress(
    progress: Callable[[dict[str, Any]], None] | None,
    stage: str,
    message: str,
    current: int | None = None,
    total: int | None = None,
) -> None:
    if progress is None:
        return
    event: dict[str, Any] = {"stage": stage, "message": message}
    if current is not None and total is not None:
        event["current"] = current
        event["total"] = total
    progress(event)


@dataclass
class RepoIndex:
    owner: str
    repo: str
    default_branch: str
    file_count: int
    chunks: list[Chunk]
    vectors: list[list[float]]
    warnings: list[str] = field(default_factory=list)
    commit: str = ""
    timings: dict[str, float] = field(default_factory=dict)
    mode: str = "simple"


def validate_chunk_mode(mode: str) -> str:
    if mode not in CHUNKING_MODES:
        allowed = " or ".join(f"'{item}'" for item in CHUNKING_MODES)
        raise SearchInputError(f"mode must be {allowed}.")
    return mode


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
        headers=_github_headers(url),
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
    progress: Callable[[dict[str, Any]], None] | None = None,
) -> list[tuple[str, str]]:
    """Download small text files from raw.githubusercontent.com, within limits."""
    texts: list[tuple[str, str]] = []
    total_bytes = 0
    quoted_branch = urllib.parse.quote(branch, safe="/")
    binary_paths: list[str] = []
    total_files = len(files)

    def warn(message: str) -> None:
        if warnings is not None:
            warnings.append(message)

    for position, entry in enumerate(files, start=1):
        _emit_progress(
            progress,
            "download",
            f"Downloading files {position}/{total_files}...",
            position,
            total_files,
        )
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


def _fetch_and_chunk(
    repo_url: str,
    fetch_json: Callable[[str], Any],
    fetch_bytes: Callable[[str], bytes | None],
    chunk_lines: int,
    max_chunks: int,
    progress: Callable[[dict[str, Any]], None] | None,
    mode: str,
) -> tuple[dict[str, Any], list[Chunk], float, float, list[str]]:
    warnings: list[str] = []
    download_start = time.perf_counter()
    _emit_progress(progress, "listing", "Fetching repository file list...")
    listing = list_repo_files(repo_url, fetch_json=fetch_json)
    files = fetch_text_files(
        listing["owner"],
        listing["repo"],
        listing["default_branch"],
        listing["files"],
        fetch_bytes=fetch_bytes,
        warnings=warnings,
        progress=progress,
    )
    download_seconds = time.perf_counter() - download_start

    chunk_start = time.perf_counter()
    chunks: list[Chunk] = []
    total_files = len(files)
    for position, (path, text) in enumerate(files, start=1):
        _emit_progress(
            progress,
            "chunking",
            f"Chunking files {position}/{total_files}...",
            position,
            total_files,
        )
        if mode == "code-aware":
            file_chunks = chunk_text_code_aware(
                path, text, chunk_lines=chunk_lines, max_chunks=None
            )
        else:
            file_chunks = chunk_text(
                path, text, chunk_lines=chunk_lines, max_chunks=None
            )
        if len(chunks) + len(file_chunks) > max_chunks:
            raise RepoTooManyChunks(
                f"Repository is too large to index: it has more than {max_chunks} "
                f"chunks (limit {max_chunks}). Try a smaller repository."
            )
        chunks.extend(file_chunks)
    chunking_seconds = time.perf_counter() - chunk_start
    return listing, chunks, download_seconds, chunking_seconds, warnings


def _same_chunks(left: Sequence[Chunk], right: Sequence[Chunk]) -> bool:
    if len(left) != len(right):
        return False
    return all(
        (a.path, a.start_line, a.end_line, a.text, a.symbol)
        == (b.path, b.start_line, b.end_line, b.text, b.symbol)
        for a, b in zip(left, right)
    )


def _embed_index(
    listing: dict[str, Any],
    chunks: list[Chunk],
    warnings: list[str],
    download_seconds: float,
    chunking_seconds: float,
    embed_passages: Callable[[list[str]], list[list[float]]] | None,
    commit: str,
    progress: Callable[[dict[str, Any]], None] | None,
    embed_batch_size: int,
    mode: str,
) -> RepoIndex:
    if embed_passages is None:
        from .embeddings import embed_passages as default_embed_passages

        embed_passages = default_embed_passages

    embed_start = time.perf_counter()
    vectors: list[list[float]] = []
    total_chunks = len(chunks)
    try:
        if total_chunks:
            _emit_progress(
                progress,
                "embedding",
                f"Embedding chunks 0/{total_chunks}...",
                0,
                total_chunks,
            )
            for start in range(0, total_chunks, embed_batch_size):
                batch = chunks[start : start + embed_batch_size]
                batch_vectors = embed_passages([chunk.text for chunk in batch])
                if len(batch_vectors) != len(batch):
                    raise EmbeddingError(
                        "Embedding count did not match chunk count."
                    )
                vectors.extend(batch_vectors)
                done = min(start + embed_batch_size, total_chunks)
                _emit_progress(
                    progress,
                    "embedding",
                    f"Embedding chunks {done}/{total_chunks}...",
                    done,
                    total_chunks,
                )
    except EmbeddingError:
        raise
    except Exception as exc:  # fastembed/onnx runtime failures
        raise EmbeddingError("Could not create embeddings for this repository.") from exc
    embedding_seconds = time.perf_counter() - embed_start

    if len(vectors) != len(chunks):
        raise EmbeddingError("Embedding count did not match chunk count.")

    timings = {
        "download_seconds": round(download_seconds, 4),
        "chunking_seconds": round(chunking_seconds, 4),
        "embedding_seconds": round(embedding_seconds, 4),
        "total_seconds": round(
            download_seconds + chunking_seconds + embedding_seconds, 4
        ),
    }

    return RepoIndex(
        owner=listing["owner"],
        repo=listing["repo"],
        default_branch=listing["default_branch"],
        file_count=listing["file_count"],
        chunks=chunks,
        vectors=vectors,
        warnings=warnings,
        commit=commit,
        timings=timings,
        mode=mode,
    )


def build_index(
    repo_url: str,
    fetch_json: Callable[[str], Any] = _request_json,
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    embed_passages: Callable[[list[str]], list[list[float]]] | None = None,
    chunk_lines: int = 40,
    max_chunks: int = MAX_CHUNKS,
    commit: str = "",
    progress: Callable[[dict[str, Any]], None] | None = None,
    embed_batch_size: int = EMBED_BATCH_SIZE,
    mode: str = "simple",
) -> RepoIndex:
    validate_chunk_mode(mode)
    if embed_batch_size <= 0:
        raise ValueError("embed_batch_size must be positive")
    listing, chunks, download_seconds, chunking_seconds, warnings = _fetch_and_chunk(
        repo_url,
        fetch_json=fetch_json,
        fetch_bytes=fetch_bytes,
        chunk_lines=chunk_lines,
        max_chunks=max_chunks,
        progress=progress,
        mode=mode,
    )
    return _embed_index(
        listing,
        chunks,
        warnings,
        download_seconds,
        chunking_seconds,
        embed_passages,
        commit,
        progress,
        embed_batch_size,
        mode,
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
            "symbol": chunk.symbol,
        }
        for chunk, vector in zip(index.chunks, index.vectors)
    ]
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]


_index_cache: dict[str, RepoIndex] = {}
_build_locks: dict[str, threading.Lock] = {}
_cache_lock = threading.Lock()


def clear_index_cache() -> None:
    with _cache_lock:
        _index_cache.clear()
        _build_locks.clear()


def _build_lock_for(key: str) -> threading.Lock:
    with _cache_lock:
        lock = _build_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _build_locks[key] = lock
        return lock


def _safe_part(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value)


def _index_file(
    directory: Path, owner: str, repo: str, commit: str, mode: str = "simple"
) -> Path:
    suffix = "" if mode == "simple" else f"__{_safe_part(mode)}"
    name = (
        f"{_safe_part(owner.lower())}__{_safe_part(repo.lower())}__"
        f"{_safe_part(commit)}{suffix}.json"
    )
    return directory / name


def _save_index(path: Path, index: RepoIndex) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "owner": index.owner,
        "repo": index.repo,
        "default_branch": index.default_branch,
        "file_count": index.file_count,
        "commit": index.commit,
        "mode": index.mode,
        "warnings": index.warnings,
        "timings": index.timings,
        "chunks": [
            {
                "path": chunk.path,
                "start_line": chunk.start_line,
                "end_line": chunk.end_line,
                "text": chunk.text,
                "symbol": chunk.symbol,
            }
            for chunk in index.chunks
        ],
        "vectors": index.vectors,
    }
    temp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        with temp_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)


def _find_prebuilt_index(
    directory: Path, owner: str, repo: str, mode: str = "simple"
) -> Path | None:
    if not directory.is_dir():
        return None
    prefix = f"{_safe_part(owner.lower())}__{_safe_part(repo.lower())}__"
    candidates = []
    for path in directory.iterdir():
        if not path.is_file() or not path.name.startswith(prefix):
            continue
        if path.name.endswith(".json.gz"):
            stem = path.name[: -len(".json.gz")]
        elif path.name.endswith(".json"):
            stem = path.name[: -len(".json")]
        else:
            continue
        tail = stem[len(prefix) :]
        if mode == "simple":
            if "__" not in tail:
                candidates.append(path)
        elif tail.endswith(f"__{_safe_part(mode)}"):
            candidates.append(path)
    candidates.sort()
    return candidates[-1] if candidates else None


def _load_index(path: Path, expected_commit: str | None = None) -> RepoIndex:
    if path.name.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            data = json.load(handle)
    else:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Invalid cached index.")
    if expected_commit is not None and data.get("commit") != expected_commit:
        raise ValueError("Cached index did not match commit.")
    raw_chunks = data["chunks"]
    raw_vectors = data["vectors"]
    if not isinstance(raw_chunks, list) or not isinstance(raw_vectors, list):
        raise ValueError("Invalid cached index.")
    chunks = [
        Chunk(
            path=item["path"],
            start_line=int(item["start_line"]),
            end_line=int(item["end_line"]),
            text=item["text"],
            symbol=str(item.get("symbol", "")),
        )
        for item in raw_chunks
    ]
    vectors = [[float(value) for value in vector] for vector in raw_vectors]
    if len(chunks) != len(vectors):
        raise ValueError("Invalid cached index vectors.")
    mode = str(data.get("mode", "simple"))
    if mode not in CHUNKING_MODES:
        mode = "simple"
    return RepoIndex(
        owner=str(data["owner"]),
        repo=str(data["repo"]),
        default_branch=str(data["default_branch"]),
        file_count=int(data["file_count"]),
        chunks=chunks,
        vectors=vectors,
        warnings=[str(message) for message in data.get("warnings", [])],
        commit=str(data["commit"]),
        timings={
            str(key): float(value)
            for key, value in data.get("timings", {}).items()
        },
        mode=mode,
    )


def _cached_prebuilt_index(
    owner: str, repo: str, mode: str = "simple"
) -> RepoIndex | None:
    prefix = f"prebuilt:{mode}:{owner.lower()}/{repo.lower()}@"
    with _cache_lock:
        for key, cached in _index_cache.items():
            if key.startswith(prefix):
                return cached
    return None


def _cache_index(key: str, index: RepoIndex) -> None:
    with _cache_lock:
        _index_cache.pop(key, None)
        while len(_index_cache) >= MAX_CACHED_REPOS:
            _index_cache.pop(next(iter(_index_cache)))
        _index_cache[key] = index


def get_index(
    repo_url: str,
    fetch_json: Callable[[str], Any] = _request_json,
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    embed_passages: Callable[[list[str]], list[list[float]]] | None = None,
    index_dir: Path | str | None = DEFAULT_INDEX_DIR,
    prebuilt_dir: Path | str | None = PREBUILT_INDEX_DIR,
    progress: Callable[[dict[str, Any]], None] | None = None,
    mode: str = "simple",
) -> tuple[RepoIndex, str, float]:
    validate_chunk_mode(mode)
    start = time.perf_counter()
    owner, repo = parse_repo_url(repo_url)

    if prebuilt_dir is not None:
        prebuilt_path = _find_prebuilt_index(Path(prebuilt_dir), owner, repo, mode)
        fallback_used = False
        if prebuilt_path is None and mode != "simple":
            prebuilt_path = _find_prebuilt_index(
                Path(prebuilt_dir), owner, repo, "simple"
            )
            fallback_used = prebuilt_path is not None
        if prebuilt_path is not None:
            cached = _cached_prebuilt_index(owner, repo, mode)
            if cached is not None:
                return cached, "memory", time.perf_counter() - start
            _emit_progress(progress, "loading", "Loading pre-built demo index...")
            try:
                loaded = _load_index(prebuilt_path)
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                loaded = None
            if loaded is not None:
                if fallback_used and loaded.mode != mode:
                    loaded.warnings.append(
                        "Code-aware index is not available for this repo; "
                        "using the simple index."
                    )
                key = (
                    f"prebuilt:{mode}:{owner.lower()}/{repo.lower()}"
                    f"@{loaded.commit}"
                )
                _cache_index(key, loaded)
                return loaded, "prebuilt", time.perf_counter() - start

    _emit_progress(progress, "listing", "Checking latest commit...")
    commit = get_latest_commit_sha(owner, repo, fetch_json=fetch_json)
    key = f"{owner.lower()}/{repo.lower()}@{commit}:{mode}"
    with _cache_lock:
        cached = _index_cache.get(key)
    if cached is not None:
        return cached, "memory", time.perf_counter() - start

    with _build_lock_for(key):
        with _cache_lock:
            cached = _index_cache.get(key)
        if cached is not None:
            return cached, "memory", time.perf_counter() - start

        directory = Path(index_dir) if index_dir is not None else None
        if directory is not None:
            path = _index_file(directory, owner, repo, commit, mode=mode)
            if path.is_file():
                _emit_progress(progress, "loading", "Loading saved index from disk...")
                try:
                    loaded = _load_index(path, expected_commit=commit)
                except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                    loaded = None
                if loaded is not None:
                    _cache_index(key, loaded)
                    return loaded, "disk", time.perf_counter() - start

        index: RepoIndex | None = None
        if mode == "code-aware":
            simple_key = f"{owner.lower()}/{repo.lower()}@{commit}:simple"
            with _cache_lock:
                simple_index = _index_cache.get(simple_key)
            if simple_index is None and directory is not None:
                simple_path = _index_file(
                    directory, owner, repo, commit, mode="simple"
                )
                if simple_path.is_file():
                    try:
                        simple_index = _load_index(
                            simple_path, expected_commit=commit
                        )
                    except (
                        OSError,
                        ValueError,
                        KeyError,
                        TypeError,
                        json.JSONDecodeError,
                    ):
                        simple_index = None
            if simple_index is not None:
                listing, chunks, download_seconds, chunking_seconds, warnings = (
                    _fetch_and_chunk(
                        repo_url,
                        fetch_json=fetch_json,
                        fetch_bytes=fetch_bytes,
                        chunk_lines=40,
                        max_chunks=MAX_CHUNKS,
                        progress=progress,
                        mode=mode,
                    )
                )
                if _same_chunks(chunks, simple_index.chunks):
                    _emit_progress(
                        progress,
                        "embedding",
                        "Reusing simple embeddings for identical chunks...",
                        len(chunks),
                        len(chunks),
                    )
                    total_seconds = round(download_seconds + chunking_seconds, 4)
                    index = RepoIndex(
                        owner=listing["owner"],
                        repo=listing["repo"],
                        default_branch=listing["default_branch"],
                        file_count=listing["file_count"],
                        chunks=simple_index.chunks,
                        vectors=simple_index.vectors,
                        warnings=warnings,
                        commit=commit,
                        timings={
                            "download_seconds": round(download_seconds, 4),
                            "chunking_seconds": round(chunking_seconds, 4),
                            "embedding_seconds": 0.0,
                            "total_seconds": total_seconds,
                        },
                        mode=mode,
                    )
                else:
                    index = _embed_index(
                        listing,
                        chunks,
                        warnings,
                        download_seconds,
                        chunking_seconds,
                        embed_passages,
                        commit,
                        progress,
                        EMBED_BATCH_SIZE,
                        mode,
                    )

        if index is None:
            index = build_index(
                repo_url,
                fetch_json=fetch_json,
                fetch_bytes=fetch_bytes,
                embed_passages=embed_passages,
                commit=commit,
                progress=progress,
                mode=mode,
            )
        if directory is not None:
            try:
                _save_index(
                    _index_file(directory, owner, repo, commit, mode=mode), index
                )
            except OSError as exc:
                index.warnings.append(f"Could not save index to disk: {exc}")
        _cache_index(key, index)
        return index, "built", 0.0


def response_metadata(
    index: RepoIndex, source: str, load_seconds: float
) -> dict[str, Any]:
    return {
        "owner": index.owner,
        "repo": index.repo,
        "default_branch": index.default_branch,
        "commit": index.commit,
        "mode": index.mode,
        "file_count": index.file_count,
        "chunk_count": len(index.chunks),
        "warnings": list(index.warnings),
        "indexing": {
            "source": source,
            "load_seconds": round(load_seconds, 4),
            "timings": {
                key: round(float(value), 4)
                for key, value in index.timings.items()
            },
        },
    }


def search_repo(
    repo_url: str,
    question: str,
    top_k: int = TOP_K_DEFAULT,
    fetch_json: Callable[[str], Any] = _request_json,
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    embed_passages: Callable[[list[str]], list[list[float]]] | None = None,
    embed_query: Callable[[str], list[float]] | None = None,
    index_dir: Path | str | None = DEFAULT_INDEX_DIR,
    prebuilt_dir: Path | str | None = PREBUILT_INDEX_DIR,
    progress: Callable[[dict[str, Any]], None] | None = None,
    mode: str = "simple",
) -> dict[str, Any]:
    cleaned = validate_question(question)
    validate_top_k(top_k)
    validate_chunk_mode(mode)
    index, source, load_seconds = get_index(
        repo_url,
        fetch_json=fetch_json,
        fetch_bytes=fetch_bytes,
        embed_passages=embed_passages,
        index_dir=index_dir,
        prebuilt_dir=prebuilt_dir,
        progress=progress,
        mode=mode,
    )
    results = search_index(index, cleaned, top_k=top_k, embed_query=embed_query)
    response = response_metadata(index, source, load_seconds)
    response["results"] = results
    return response
