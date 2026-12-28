"""Fixed-size line chunking and text file eligibility limits."""

from __future__ import annotations

import os
from dataclasses import dataclass

CHUNK_SIZE_LINES = 40
MAX_CHUNKS = 3000
MAX_FILE_SIZE_BYTES = 200_000
MAX_TOTAL_FILE_BYTES = 3_000_000

BINARY_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".bmp",
    ".svg",
    ".pdf",
    ".zip",
    ".gz",
    ".tgz",
    ".tar",
    ".bz2",
    ".xz",
    ".7z",
    ".rar",
    ".jar",
    ".war",
    ".class",
    ".pyc",
    ".pyo",
    ".so",
    ".dll",
    ".dylib",
    ".exe",
    ".bin",
    ".o",
    ".a",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".eot",
    ".mp3",
    ".mp4",
    ".wav",
    ".mov",
    ".avi",
    ".mkv",
    ".sqlite",
    ".db",
    ".onnx",
    ".pt",
    ".pth",
    ".whl",
    ".lock",
}


@dataclass(frozen=True)
class Chunk:
    path: str
    start_line: int
    end_line: int
    text: str


def is_text_file(path: str, size: int) -> bool:
    """Return True when a listed file is small enough and not obviously binary."""
    if not isinstance(path, str) or not path:
        return False
    if not isinstance(size, int) or size <= 0 or size > MAX_FILE_SIZE_BYTES:
        return False
    _, extension = os.path.splitext(path.lower())
    return extension not in BINARY_EXTENSIONS


def chunk_text(
    path: str,
    text: str,
    chunk_lines: int = CHUNK_SIZE_LINES,
    max_chunks: int | None = MAX_CHUNKS,
) -> list[Chunk]:
    """Split text into fixed-size, non-overlapping line chunks."""
    if chunk_lines <= 0:
        raise ValueError("chunk_lines must be positive")
    if max_chunks is not None and max_chunks <= 0:
        return []

    lines = text.splitlines()
    chunks: list[Chunk] = []
    for start in range(0, len(lines), chunk_lines):
        if max_chunks is not None and len(chunks) >= max_chunks:
            break
        end = min(start + chunk_lines, len(lines))
        segment = lines[start:end]
        if not any(line.strip() for line in segment):
            continue
        chunks.append(
            Chunk(
                path=path,
                start_line=start + 1,
                end_line=end,
                text="\n".join(segment),
            )
        )
    return chunks
