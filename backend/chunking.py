"""Simple and code-aware Python chunking with text file eligibility limits."""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

CHUNK_SIZE_LINES = 40
MAX_CHUNKS = 150
MAX_FILE_SIZE_BYTES = 200_000
MAX_TOTAL_FILE_BYTES = 3_000_000
MAX_CODE_CHUNK_CHARS = 1200  # Conservative size under bge-small's 512-token limit.

CHUNKING_MODES = ("simple", "code-aware")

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
    symbol: str = ""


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


@lru_cache(maxsize=1)
def _python_parser():
    import tree_sitter_python
    from tree_sitter import Language, Parser

    return Parser(Language(tree_sitter_python.language()))


def _trim_range(lines: list[str], start: int, end: int) -> tuple[int, int] | None:
    while start <= end and not lines[start].strip():
        start += 1
    while end >= start and not lines[end].strip():
        end -= 1
    if start > end:
        return None
    return start, end


def _make_chunk(
    path: str,
    lines: list[str],
    start: int,
    end: int,
    symbol: str,
) -> Chunk | None:
    trimmed = _trim_range(lines, start, end)
    if trimmed is None:
        return None
    start, end = trimmed
    return Chunk(
        path=path,
        start_line=start + 1,
        end_line=end + 1,
        text="\n".join(lines[start : end + 1]),
        symbol=symbol,
    )


def _split_lines_safe(
    path: str,
    lines: list[str],
    start: int,
    end: int,
    symbol: str,
    max_chars: int,
) -> list[Chunk]:
    """Split a line range into chunks no larger than max_chars."""
    trimmed = _trim_range(lines, start, end)
    if trimmed is None:
        return []
    start, end = trimmed
    pieces: list[Chunk] = []
    buffer: list[str] = []
    buffer_start = start
    buffer_len = 0

    def flush(buffer_end: int) -> None:
        nonlocal buffer, buffer_len
        if not buffer:
            return
        pieces.append(
            Chunk(
                path=path,
                start_line=buffer_start + 1,
                end_line=buffer_end + 1,
                text="\n".join(buffer),
                symbol=symbol,
            )
        )
        buffer = []
        buffer_len = 0

    for index in range(start, end + 1):
        line = lines[index]
        if len(line) > max_chars:
            flush(index - 1)
            for offset in range(0, len(line), max_chars):
                pieces.append(
                    Chunk(
                        path=path,
                        start_line=index + 1,
                        end_line=index + 1,
                        text=line[offset : offset + max_chars],
                        symbol=symbol,
                    )
                )
            buffer_start = index + 1
            continue
        if buffer and buffer_len + 1 + len(line) > max_chars:
            flush(index - 1)
            buffer_start = index
            candidate_len = len(line)
        elif not buffer:
            buffer_start = index
            candidate_len = len(line)
        else:
            candidate_len = buffer_len + 1 + len(line)
        buffer.append(line)
        buffer_len = candidate_len
    flush(end)
    return pieces


def _node_end_row(node) -> int:
    row = node.end_point.row
    if node.end_point.column == 0 and row > node.start_point.row:
        row -= 1
    return row


def _definition_node(node):
    if node.type == "decorated_definition":
        inner = node.child_by_field_name("definition")
        if inner is not None:
            return inner
    return node


def _definition_kind_and_name(node) -> tuple[str, str]:
    inner = _definition_node(node)
    if inner.type == "function_definition":
        kind = "function"
    elif inner.type == "class_definition":
        kind = "class"
    else:
        kind = ""
    name_node = inner.child_by_field_name("name")
    name = ""
    if name_node is not None:
        name = name_node.text.decode("utf-8", errors="replace")
    return kind, name


def _is_method_node(node) -> bool:
    inner = _definition_node(node)
    return inner.type == "function_definition"


def _emit_function_chunks(
    path: str,
    lines: list[str],
    node,
    symbol: str,
    max_chars: int,
) -> list[Chunk]:
    start = node.start_point.row
    end = _node_end_row(node)
    whole = _make_chunk(path, lines, start, end, symbol)
    if whole is None:
        return []
    if len(whole.text) <= max_chars:
        return [whole]
    return _split_lines_safe(path, lines, start, end, symbol, max_chars)


def _emit_class_chunks(
    path: str,
    lines: list[str],
    node,
    class_name: str,
    max_chars: int,
) -> list[Chunk]:
    start = node.start_point.row
    end = _node_end_row(node)
    whole = _make_chunk(path, lines, start, end, class_name)
    if whole is None:
        return []
    if len(whole.text) <= max_chars:
        return [whole]

    inner = _definition_node(node)
    body = inner.child_by_field_name("body")
    if body is None:
        return _split_lines_safe(path, lines, start, end, class_name, max_chars)

    methods = [child for child in body.children if _is_method_node(child)]
    if not methods:
        return _split_lines_safe(path, lines, start, end, class_name, max_chars)

    chunks: list[Chunk] = []
    cursor = start
    for method in methods:
        method_start = method.start_point.row
        method_end = _node_end_row(method)
        if method_start > cursor:
            chunks.extend(
                _split_lines_safe(
                    path, lines, cursor, method_start - 1, class_name, max_chars
                )
            )
        _, method_name = _definition_kind_and_name(method)
        symbol = f"{class_name}.{method_name}" if method_name else class_name
        chunks.extend(
            _emit_function_chunks(path, lines, method, symbol, max_chars)
        )
        cursor = max(cursor, method_end + 1)
    if cursor <= end:
        chunks.extend(
            _split_lines_safe(path, lines, cursor, end, class_name, max_chars)
        )
    return chunks


def _starts_with_class(text: str) -> bool:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("@", "#")):
            continue
        return stripped.startswith("class ")
    return False


def _merge_group(chunk: Chunk, class_names: set[str], symbol_counts: Counter) -> tuple[str, str]:
    symbol = chunk.symbol
    if not symbol:
        return ("locked", "")
    if symbol == "module":
        return ("module", "")
    if "." in symbol:
        if symbol_counts[symbol] > 1:
            return ("locked", symbol)
        return ("method", symbol.split(".", 1)[0])
    if symbol in class_names:
        return ("class", symbol)
    if symbol_counts[symbol] > 1:
        return ("locked", symbol)
    return ("function", "")


def _merge_small_chunks(
    path: str,
    lines: list[str],
    chunks: list[Chunk],
    max_chars: int,
) -> list[Chunk]:
    """Merge neighbouring whole-unit chunks in the same scope up to max_chars."""
    if not chunks:
        return chunks
    class_names = {
        chunk.symbol for chunk in chunks if _starts_with_class(chunk.text)
    }
    symbol_counts = Counter(chunk.symbol for chunk in chunks if chunk.symbol)
    merged: list[tuple[Chunk, tuple[str, str], list[str]]] = []

    for chunk in chunks:
        group = _merge_group(chunk, class_names, symbol_counts)
        if merged:
            previous, previous_group, previous_symbols = merged[-1]
            can_merge = (
                group[0] in {"module", "function", "method"}
                and group == previous_group
                and previous.end_line < chunk.start_line
            )
            if can_merge:
                gap = lines[previous.end_line : chunk.start_line - 1]
                merged_text = "\n".join(
                    lines[previous.start_line - 1 : chunk.end_line]
                )
                if (
                    all(not line.strip() for line in gap)
                    and len(merged_text) <= max_chars
                ):
                    symbols = list(previous_symbols)
                    if chunk.symbol and chunk.symbol not in symbols:
                        symbols.append(chunk.symbol)
                    new_chunk = Chunk(
                        path=path,
                        start_line=previous.start_line,
                        end_line=chunk.end_line,
                        text=merged_text,
                        symbol=", ".join(symbols),
                    )
                    merged[-1] = (new_chunk, previous_group, symbols)
                    continue
        merged.append((chunk, group, [chunk.symbol] if chunk.symbol else []))
    return [item[0] for item in merged]


def _chunk_python_tree(
    path: str,
    lines: list[str],
    max_chars: int,
) -> list[Chunk] | None:
    try:
        parser = _python_parser()
        source = "\n".join(lines).encode("utf-8")
        tree = parser.parse(source)
    except Exception:
        return None
    root = tree.root_node
    if root.has_error:
        return None

    chunks: list[Chunk] = []
    pending: list[int] | None = None

    def flush_module() -> None:
        nonlocal pending
        if pending is None:
            return
        module_start, module_end = pending
        chunks.extend(
            _split_lines_safe(
                path, lines, module_start, module_end, "module", max_chars
            )
        )
        pending = None

    for child in root.children:
        kind, name = _definition_kind_and_name(child)
        if kind == "function":
            flush_module()
            chunks.extend(
                _emit_function_chunks(path, lines, child, name, max_chars)
            )
        elif kind == "class":
            flush_module()
            chunks.extend(
                _emit_class_chunks(path, lines, child, name, max_chars)
            )
        else:
            child_start = child.start_point.row
            child_end = _node_end_row(child)
            if pending is None:
                pending = [child_start, child_end]
            else:
                pending[0] = min(pending[0], child_start)
                pending[1] = max(pending[1], child_end)
    flush_module()
    return chunks


def chunk_text_code_aware(
    path: str,
    text: str,
    chunk_lines: int = CHUNK_SIZE_LINES,
    max_chunks: int | None = MAX_CHUNKS,
    max_chars: int = MAX_CODE_CHUNK_CHARS,
) -> list[Chunk]:
    """Split Python with Tree-sitter; fall back to simple splitting otherwise."""
    if not path.lower().endswith((".py", ".pyi")) or max_chars <= 0:
        return chunk_text(path, text, chunk_lines=chunk_lines, max_chunks=max_chunks)
    if max_chunks is not None and max_chunks <= 0:
        return []

    lines = text.splitlines()
    chunks = _chunk_python_tree(path, lines, max_chars)
    if chunks is None:
        return chunk_text(path, text, chunk_lines=chunk_lines, max_chunks=max_chunks)
    chunks = _merge_small_chunks(path, lines, chunks, max_chars)
    if max_chunks is not None:
        return chunks[:max_chunks]
    return chunks
