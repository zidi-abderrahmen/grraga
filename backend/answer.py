"""Answer a repo question with Groq using the top retrieved chunks."""

from __future__ import annotations

import copy
import gzip
import json
import queue
import re
import threading
from pathlib import Path
from typing import Any, Callable, Iterator

from .limits import record_model_call
from .repo import RepoError

from .llm import (
    LLMError,
    MAX_ANSWER_TOKENS,
    GroqResult,
    build_messages,
    call_llm,
    estimate_request_tokens,
    get_configured_model,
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
COMPARE_SIDES = (("simple", "simple"), ("code-aware", "code_aware"))
SAVED_COMPARE_DIR = Path(__file__).resolve().parent / "prebuilt_compare"
_CITATION_MARKER_RE = re.compile(r"【\s*(\d+)\s*†[^】]*】")


def normalize_citations(answer: str) -> str:
    """Convert provider-style 【n†Lx-Ly】 markers to plain [n] citations."""
    if not isinstance(answer, str):
        return answer
    return _CITATION_MARKER_RE.sub(r"[\1]", answer)


def _model_identity(result: Any) -> tuple[str, str]:
    if not isinstance(result, dict):
        return "", ""
    provider = result.get("provider")
    model = result.get("model")
    return (
        str(provider or "").strip(),
        str(model or "").strip(),
    )


def _model_label(identity: tuple[str, str]) -> str:
    provider, model = identity
    return f"{model or 'unknown model'} ({provider or 'unknown provider'})"


def _comparison_model_warning(comparison: dict[str, Any]) -> str:
    simple_side = comparison.get("simple")
    code_side = comparison.get("code_aware")
    if not isinstance(simple_side, dict) or not isinstance(code_side, dict):
        return ""
    if not (simple_side.get("ok") and code_side.get("ok")):
        return ""
    simple_model = _model_identity(simple_side.get("result"))
    code_model = _model_identity(code_side.get("result"))
    if simple_model == code_model:
        return ""
    return (
        "Warning: Simple and Code-aware answers came from different "
        f"models (Simple: {_model_label(simple_model)}; Code-aware: "
        f"{_model_label(code_model)}). This is not a fair comparison."
    )


def _normalize_usage(raw_usage: Any) -> dict[str, int]:
    usage = {key: 0 for key in _USAGE_KEYS}
    if isinstance(raw_usage, dict):
        for key in _USAGE_KEYS:
            value = raw_usage.get(key, 0)
            if isinstance(value, int):
                usage[key] = value
    return usage


def _normalize_chat_result(
    raw: Any,
) -> tuple[str, str, bool, dict[str, int], str, str]:
    if isinstance(raw, GroqResult):
        finish_reason = raw.finish_reason or ""
        return (
            raw.answer,
            finish_reason,
            raw.truncated or finish_reason == "length",
            _normalize_usage(raw.usage),
            raw.provider or "groq",
            raw.model or "",
        )
    if isinstance(raw, dict):
        answer = raw.get("answer", raw.get("content", ""))
        finish_reason = str(raw.get("finish_reason") or "")
        provider = raw.get("provider")
        provider = provider.strip() if isinstance(provider, str) and provider.strip() else "groq"
        model = raw.get("model")
        model = model.strip() if isinstance(model, str) else ""
        return (
            answer if isinstance(answer, str) else "",
            finish_reason,
            bool(raw.get("truncated")) or finish_reason == "length",
            _normalize_usage(raw.get("usage")),
            provider,
            model,
        )
    if isinstance(raw, str):
        return raw, "stop", False, _normalize_usage(None), "groq", ""
    raise LLMError("Unexpected chat response.")


def _prepare_answer(
    repo_url: str,
    cleaned: str,
    top_k: int,
    mode: str,
    fetch_json: Callable[[str], Any],
    fetch_bytes: Callable[[str], bytes | None],
    embed_passages: Callable[[list[str]], list[list[float]]] | None,
    embed_query: Callable[[str], list[float]] | None,
    index_dir: Path | str | None,
    prebuilt_dir: Path | str | None,
    progress: Callable[[dict[str, Any]], None] | None,
) -> dict[str, Any]:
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
    return {
        "index": index,
        "source": source,
        "load_seconds": load_seconds,
        "messages": messages,
        "chunks": used_chunks,
    }


def _answer_from_prepared(
    prepared: dict[str, Any],
    cleaned: str,
    chat_fn: Callable[[list[dict[str, str]]], Any],
) -> dict[str, Any]:
    index = prepared["index"]
    source = prepared["source"]
    load_seconds = prepared["load_seconds"]
    messages = prepared["messages"]
    used_chunks = prepared["chunks"]
    record_model_call()
    answer, finish_reason, truncated, usage, provider, model = _normalize_chat_result(
        chat_fn(messages)
    )
    if not isinstance(answer, str) or not answer.strip():
        raise LLMError("The model returned an empty answer.")
    answer = normalize_citations(answer)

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
            "model": model or get_configured_model(),
            "provider": provider,
            "saved": False,
            "saved_at": "",
        }
    )
    return response


def answer_repo(
    repo_url: str,
    question: str,
    top_k: int = TOP_K_DEFAULT,
    fetch_json: Callable[[str], Any] = _request_json,
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    embed_passages: Callable[[list[str]], list[list[float]]] | None = None,
    embed_query: Callable[[str], list[float]] | None = None,
    index_dir: Path | str | None = DEFAULT_INDEX_DIR,
    chat_fn: Callable[[list[dict[str, str]]], Any] = call_llm,
    prebuilt_dir: Path | str | None = PREBUILT_INDEX_DIR,
    progress: Callable[[dict[str, Any]], None] | None = None,
    mode: str = "simple",
) -> dict[str, Any]:
    cleaned = validate_question(question)
    validate_top_k(top_k)
    validate_chunk_mode(mode)
    prepared = _prepare_answer(
        repo_url,
        cleaned,
        top_k,
        mode,
        fetch_json,
        fetch_bytes,
        embed_passages,
        embed_query,
        index_dir,
        prebuilt_dir,
        progress,
    )
    return _answer_from_prepared(prepared, cleaned, chat_fn)


def _chunk_identity(chunks: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    return [
        (
            chunk.get("path"),
            chunk.get("start_line"),
            chunk.get("end_line"),
            chunk.get("text"),
            chunk.get("symbol", ""),
            bool(chunk.get("truncated")),
        )
        for chunk in chunks
    ]


def _same_retrieved_chunks(
    left: list[dict[str, Any]], right: list[dict[str, Any]]
) -> bool:
    return _chunk_identity(left) == _chunk_identity(right)


def _failed_side(mode: str, exc: Exception) -> dict[str, Any]:
    if isinstance(exc, RepoError):
        return {
            "mode": mode,
            "ok": False,
            "status": exc.status_code,
            "error": str(exc),
            "result": None,
        }
    return {
        "mode": mode,
        "ok": False,
        "status": 502,
        "error": "Unexpected server error.",
        "result": None,
    }


def compare_repo(
    repo_url: str,
    question: str,
    top_k: int = TOP_K_DEFAULT,
    answer_fn: Callable[..., dict[str, Any]] | None = None,
    progress: Callable[[dict[str, Any]], None] | None = None,
    model: str = "",
    fetch_json: Callable[[str], Any] = _request_json,
    fetch_bytes: Callable[[str], bytes | None] = _request_bytes,
    embed_passages: Callable[[list[str]], list[list[float]]] | None = None,
    embed_query: Callable[[str], list[float]] | None = None,
    index_dir: Path | str | None = DEFAULT_INDEX_DIR,
    prebuilt_dir: Path | str | None = PREBUILT_INDEX_DIR,
    chat_fn: Callable[[list[dict[str, str]]], Any] = call_llm,
) -> dict[str, Any]:
    """Run simple and code-aware answers, isolating failures per side."""
    cleaned = validate_question(question)
    validate_top_k(top_k)
    comparison: dict[str, Any] = {
        "question": cleaned,
        "saved": False,
        "saved_at": "",
        "model": model or get_configured_model(),
        "warning": "",
        "note": "",
        "simple": None,
        "code_aware": None,
    }

    if answer_fn is not None:
        for mode, key in COMPARE_SIDES:
            def mode_progress(event: dict[str, Any], side_mode: str = mode) -> None:
                if progress is not None:
                    progress({**event, "mode": side_mode})

            try:
                result = answer_fn(
                    repo_url,
                    cleaned,
                    top_k=top_k,
                    mode=mode,
                    progress=mode_progress if progress is not None else None,
                )
                side = {
                    "mode": mode,
                    "ok": True,
                    "status": 200,
                    "error": "",
                    "result": result,
                }
                if isinstance(result, dict) and result.get("model") and not model:
                    comparison["model"] = str(result["model"])
            except Exception as exc:
                side = _failed_side(mode, exc)
            comparison[key] = side
        comparison["warning"] = _comparison_model_warning(comparison)
        return comparison

    prepared: dict[str, dict[str, Any]] = {}
    for mode, key in COMPARE_SIDES:
        def mode_progress(event: dict[str, Any], side_mode: str = mode) -> None:
            if progress is not None:
                progress({**event, "mode": side_mode})

        try:
            prepared[mode] = _prepare_answer(
                repo_url,
                cleaned,
                top_k,
                mode,
                fetch_json,
                fetch_bytes,
                embed_passages,
                embed_query,
                index_dir,
                prebuilt_dir,
                mode_progress if progress is not None else None,
            )
        except Exception as exc:
            comparison[key] = _failed_side(mode, exc)

    def record_side(mode: str, key: str, result: dict[str, Any]) -> None:
        comparison[key] = {
            "mode": mode,
            "ok": True,
            "status": 200,
            "error": "",
            "result": result,
        }
        if isinstance(result, dict) and result.get("model") and not model:
            comparison["model"] = str(result["model"])

    if (
        len(prepared) == len(COMPARE_SIDES)
        and _same_retrieved_chunks(
            prepared["simple"]["chunks"], prepared["code-aware"]["chunks"]
        )
    ):
        try:
            shared_result = _answer_from_prepared(
                prepared["simple"], cleaned, chat_fn
            )
        except Exception as exc:
            for mode, key in COMPARE_SIDES:
                comparison[key] = _failed_side(mode, exc)
        else:
            for mode, key in COMPARE_SIDES:
                record_side(mode, key, copy.deepcopy(shared_result))
            comparison["note"] = (
                "Simple and Code-aware retrieved the same chunks, so they share "
                "one answer and only one model call was charged."
            )
    else:
        for mode, key in COMPARE_SIDES:
            if mode not in prepared:
                continue
            try:
                result = _answer_from_prepared(
                    prepared[mode], cleaned, chat_fn
                )
            except Exception as exc:
                comparison[key] = _failed_side(mode, exc)
            else:
                record_side(mode, key, result)

    comparison["warning"] = _comparison_model_warning(comparison)
    return comparison


def load_saved_comparisons(
    directory: Path | str | None = SAVED_COMPARE_DIR,
) -> list[dict[str, Any]]:
    """Load bundled saved comparison results without calling any model."""
    if directory is None:
        return []
    folder = Path(directory)
    if not folder.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        try:
            if path.name.endswith(".json.gz"):
                with gzip.open(path, "rt", encoding="utf-8") as handle:
                    data = json.load(handle)
            elif path.name.endswith(".json"):
                with path.open("r", encoding="utf-8") as handle:
                    data = json.load(handle)
            else:
                continue
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if isinstance(data, dict):
            raw_entries = data.get("comparisons", [])
        elif isinstance(data, list):
            raw_entries = data
        else:
            continue
        for entry in raw_entries:
            if not isinstance(entry, dict):
                continue
            if not entry.get("question") or not entry.get("simple") or not entry.get("code_aware"):
                continue
            if not entry.get("warning"):
                entry["warning"] = _comparison_model_warning(entry)
            entries.append(entry)
    return entries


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


def stream_compare_events(
    repo_url: str,
    question: str,
    top_k: int = TOP_K_DEFAULT,
    compare_fn: Callable[..., dict[str, Any]] | None = None,
) -> Iterator[dict[str, Any]]:
    """Run a comparison in a worker and yield progress/result events."""
    run = compare_fn if compare_fn is not None else compare_repo
    events: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def progress(event: dict[str, Any]) -> None:
        events.put({"type": "progress", **event})

    def worker() -> None:
        try:
            result = run(repo_url, question, top_k=top_k, progress=progress)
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
