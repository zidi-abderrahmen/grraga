"""Answer a repo question with Groq using the top retrieved chunks."""

from __future__ import annotations

import queue
import threading
from pathlib import Path
from typing import Any, Callable, Iterator

from .repo import RepoError

from .llm import (
    LLMError,
    MAX_ANSWER_TOKENS,
    GroqResult,
    build_messages,
    call_groq,
    estimate_request_tokens,
)
from .search import (
    DEFAULT_INDEX_DIR,
    PREBUILT_INDEX_DIR,
    TOP_K_DEFAULT,
    _request_bytes,
    _request_json,
    get_index,
    response_metadata,
    search_index,
    validate_chunk_mode,
    validate_question,
    validate_top_k,
)

_USAGE_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens")


def _normalize_usage(raw_usage: Any) -> dict[str, int]:
    usage = {key: 0 for key in _USAGE_KEYS}
    if isinstance(raw_usage, dict):
        for key in _USAGE_KEYS:
            value = raw_usage.get(key, 0)
            if isinstance(value, int):
                usage[key] = value
    return usage


def _normalize_chat_result(raw: Any) -> tuple[str, str, bool, dict[str, int]]:
    if isinstance(raw, GroqResult):
        finish_reason = raw.finish_reason or ""
        return (
            raw.answer,
            finish_reason,
            raw.truncated or finish_reason == "length",
            _normalize_usage(raw.usage),
        )
    if isinstance(raw, dict):
        answer = raw.get("answer", raw.get("content", ""))
        finish_reason = str(raw.get("finish_reason") or "")
        return (
            answer if isinstance(answer, str) else "",
            finish_reason,
            bool(raw.get("truncated")) or finish_reason == "length",
            _normalize_usage(raw.get("usage")),
        )
    if isinstance(raw, str):
        return raw, "stop", False, _normalize_usage(None)
    raise LLMError("Unexpected chat response.")


def answer_repo(
    repo_url: str,
    question: str,
    top_k: int = TOP_K_DEFAULT,
    fetch_json: Callable[[str], Any] = _request_json,
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    embed_passages: Callable[[list[str]], list[list[float]]] | None = None,
    embed_query: Callable[[str], list[float]] | None = None,
    index_dir: Path | str | None = DEFAULT_INDEX_DIR,
    chat_fn: Callable[[list[dict[str, str]]], Any] = call_groq,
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
    candidates = search_index(index, cleaned, top_k=top_k, embed_query=embed_query)
    messages, used_chunks = build_messages(cleaned, candidates)
    answer, finish_reason, truncated, usage = _normalize_chat_result(chat_fn(messages))
    if not isinstance(answer, str) or not answer.strip():
        raise LLMError("Groq returned an empty answer.")

    response = response_metadata(index, source, load_seconds)
    if truncated:
        response["warnings"].append(
            "Answer was cut off at the output limit. Ask a narrower question or try again."
        )
    response.update(
        {
            "question": cleaned,
            "answer": answer.strip(),
            "finish_reason": finish_reason,
            "usage": usage,
            "chunks": used_chunks,
            "request_tokens_estimate": estimate_request_tokens(
                messages, max_answer_tokens=MAX_ANSWER_TOKENS
            ),
        }
    )
    return response


def stream_answer_events(
    repo_url: str,
    question: str,
    top_k: int = TOP_K_DEFAULT,
    answer_fn: Callable[..., dict[str, Any]] | None = None,
    mode: str = "simple",
) -> Iterator[dict[str, Any]]:
    """Run the answer flow in a worker and yield progress/result events."""
    run = answer_fn if answer_fn is not None else answer_repo
    events: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def progress(event: dict[str, Any]) -> None:
        events.put({"type": "progress", **event})

    def worker() -> None:
        try:
            result = run(
                repo_url, question, top_k=top_k, mode=mode, progress=progress
            )
            events.put({"type": "result", "data": result})
        except RepoError as exc:
            events.put(
                {"type": "error", "status": exc.status_code, "detail": str(exc)}
            )
        except Exception:
            events.put(
                {
                    "type": "error",
                    "status": 502,
                    "detail": "Unexpected server error.",
                }
            )
        finally:
            events.put(None)

    threading.Thread(target=worker, daemon=True).start()
    while True:
        event = events.get()
        if event is None:
            break
        yield event
