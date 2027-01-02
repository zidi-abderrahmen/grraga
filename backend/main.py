"""FastAPI app for the GitHub Repository RAG Assistant."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterator
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from .answer import (
    answer_repo,
    compare_repo,
    load_saved_comparisons,
    stream_answer_events,
    stream_compare_events,
)
from .llm import get_active_model_info
from .limits import (
    COMPARE_MODEL_CALLS,
    DAILY_MODEL_CALL_LIMIT,
    GLOBAL_DAILY_MODEL_CALL_LIMIT,
    Reservation,
    get_visitor_ip,
    limiter,
    reservation_scope,
)
from .repo import MAX_URL_LENGTH, RepoError, list_repo_files
from .search import (
    MAX_QUESTION_LENGTH,
    TOP_K_DEFAULT,
    TOP_K_MAX,
    search_repo,
)

app = FastAPI(title="GitHub Repository RAG Assistant")

FRONTEND_ORIGIN = os.environ.get("FRONTEND_ORIGIN", "")
DEV_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}

logger = logging.getLogger("backend.requests")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    _request_handler = logging.StreamHandler()
    _request_handler.setFormatter(
        logging.Formatter("%(levelname)s:%(name)s:%(message)s")
    )
    logger.addHandler(_request_handler)


def _clean_log_value(value: Any, limit: int = 160) -> str:
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    return text[:limit]


def _log_answer_outcome(
    outcome: str,
    *,
    provider: str = "",
    status: int | None = None,
    error: str = "",
) -> None:
    parts = [
        f"outcome={outcome}",
        f"provider={_clean_log_value(provider) or 'none'}",
    ]
    if status is not None:
        parts.append(f"status={status}")
    if error:
        parts.append(f"error={_clean_log_value(error)}")
    # Never log the question or visitor IP address here.
    logger.info("answer request %s", " ".join(parts))


def _provider_from_result(result: Any) -> str:
    if isinstance(result, dict):
        provider = result.get("provider")
        if isinstance(provider, str) and provider.strip():
            return provider.strip()
    return "none"


def _log_exception_outcome(exc: BaseException) -> None:
    status = getattr(exc, "status_code", None)
    if not isinstance(status, int):
        status = 500
    outcome = "limit" if status == 429 else "error"
    error = str(exc) if isinstance(exc, RepoError) else type(exc).__name__
    _log_answer_outcome(outcome, status=status, error=error)


def _log_comparison_outcome(comparison: Any, status: int = 200) -> None:
    if not isinstance(comparison, dict):
        _log_answer_outcome("ok", provider="none", status=status)
        return
    sides = (
        ("simple", comparison.get("simple")),
        ("code_aware", comparison.get("code_aware")),
    )
    providers: list[str] = []
    failures: list[tuple[str, dict[str, Any]]] = []
    for name, side in sides:
        if not isinstance(side, dict):
            failures.append((name, {"status": status, "error": "missing side"}))
        elif side.get("ok"):
            provider = _provider_from_result(side.get("result"))
            if provider not in providers:
                providers.append(provider)
        else:
            failures.append((name, side))
    if not failures:
        _log_answer_outcome(
            "ok", provider=",".join(providers) or "none", status=status
        )
        return
    failed_statuses = [
        side.get("status")
        for _, side in failures
        if isinstance(side.get("status"), int)
    ]
    all_failed = len(failures) == len(sides)
    if all_failed and failed_statuses and all(
        code == 429 for code in failed_statuses
    ):
        outcome = "limit"
        provider = "none"
    else:
        outcome = "error"
        provider = ",".join(providers) or "none"
    error = "; ".join(
        f"{name}: {side.get('error', 'error')}" for name, side in failures
    )
    _log_answer_outcome(
        outcome,
        provider=provider,
        status=failed_statuses[0] if failed_statuses else status,
        error=error,
    )

@app.middleware("http")
async def origin_cors_middleware(request: Request, call_next):
    origin = request.headers.get("origin", "")

    if request.url.path == "/health":
        allow_origin = "*"
    elif origin in DEV_ORIGINS:
        allow_origin = origin
    elif FRONTEND_ORIGIN and origin == FRONTEND_ORIGIN:
        allow_origin = origin
    else:
        allow_origin = None

    if request.method == "OPTIONS":
        if allow_origin:
            return PlainTextResponse(
                "OK",
                status_code=200,
                headers={
                    "Access-Control-Allow-Origin": allow_origin,
                    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                    "Access-Control-Allow-Headers": "Content-Type",
                    "Access-Control-Max-Age": "86400",
                },
            )
        return PlainTextResponse("Forbidden", status_code=403)

    response = await call_next(request)
    if allow_origin:
        response.headers["Access-Control-Allow-Origin"] = allow_origin
        response.headers["Vary"] = "Origin"
    return response


class RepoRequest(BaseModel):
    repo_url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)


class FileEntry(BaseModel):
    path: str
    size: int


class FileListResponse(BaseModel):
    owner: str
    repo: str
    default_branch: str
    file_count: int
    files: list[FileEntry]


class SearchRequest(BaseModel):
    repo_url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)
    top_k: int = Field(default=TOP_K_DEFAULT, ge=1, le=TOP_K_MAX)
    mode: Literal["simple", "code-aware"] = "simple"


class CompareRequest(BaseModel):
    repo_url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)
    top_k: int = Field(default=TOP_K_DEFAULT, ge=1, le=TOP_K_MAX)


class SearchResult(BaseModel):
    path: str
    start_line: int
    end_line: int
    score: float
    text: str
    symbol: str = ""


class IndexingInfo(BaseModel):
    source: str
    load_seconds: float
    timings: dict[str, float]


class SearchResponse(BaseModel):
    owner: str
    repo: str
    default_branch: str
    commit: str
    file_count: int
    chunk_count: int
    warnings: list[str]
    indexing: IndexingInfo
    results: list[SearchResult]


class AnswerChunk(BaseModel):
    label: int
    path: str
    start_line: int
    end_line: int
    score: float
    text: str
    truncated: bool = False
    symbol: str = ""


class TokenUsage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class AnswerResponse(BaseModel):
    owner: str
    repo: str
    default_branch: str
    commit: str
    file_count: int
    chunk_count: int
    warnings: list[str]
    indexing: IndexingInfo
    question: str
    answer: str
    finish_reason: str
    usage: TokenUsage
    chunks: list[AnswerChunk]
    request_tokens_estimate: int
    model: str = ""
    provider: str = ""
    saved: bool = False
    saved_at: str = ""


class CompareSide(BaseModel):
    mode: str
    ok: bool
    status: int = 200
    error: str = ""
    result: AnswerResponse | None = None


class CompareResponse(BaseModel):
    question: str
    saved: bool = False
    saved_at: str = ""
    model: str = ""
    warning: str = ""
    note: str = ""
    simple: CompareSide
    code_aware: CompareSide


class SavedCompareEntry(CompareResponse):
    id: str = ""
    repo_url: str = ""


class SavedCompareList(BaseModel):
    demos: list[SavedCompareEntry]


class QuotaResponse(BaseModel):
    used: int
    limit: int
    remaining: int


class ActiveModelResponse(BaseModel):
    model: str
    provider: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _reserve_model_calls(
    request: Request, cost: int, compare: bool = False
) -> Reservation:
    visitor_ip = get_visitor_ip(request)
    reservation, remaining, reason = limiter.try_reserve(visitor_ip, cost)
    if reservation is not None:
        return reservation
    if reason == "global":
        detail = (
            f"Global daily limit reached: the service has used all "
            f"{GLOBAL_DAILY_MODEL_CALL_LIMIT} live model calls today. "
            "Saved demos are free; try again after midnight UTC."
        )
    elif compare:
        detail = (
            f"Daily limit reached: compare mode uses {COMPARE_MODEL_CALLS} live "
            f"model calls, and you have {remaining} of "
            f"{DAILY_MODEL_CALL_LIMIT} left today. Saved demos are free; try a "
            "single answer or come back after midnight UTC."
        )
    else:
        detail = (
            f"Daily limit reached: you have used all {DAILY_MODEL_CALL_LIMIT} "
            "live model calls today. Saved demos are free; try again after "
            "midnight UTC."
        )
    _log_answer_outcome(
        "limit",
        provider="none",
        status=429,
        error=("global daily limit reached" if reason == "global" else "daily limit reached"),
    )
    raise HTTPException(status_code=429, detail=detail)


def _finalize_answer_reservation(
    reservation: Reservation, result: Any = None
) -> None:
    if result is not None and reservation.model_calls == 0:
        # Injected answer functions (tests/local) may not record model calls.
        reservation.model_calls = reservation.cost
    reservation.finalize()


def _finalize_compare_reservation(
    reservation: Reservation, comparison: Any = None
) -> None:
    if isinstance(comparison, dict) and reservation.model_calls == 0:
        sides = (comparison.get("simple"), comparison.get("code_aware"))
        if any(isinstance(side, dict) and side.get("ok") for side in sides):
            reservation.model_calls = reservation.cost
    reservation.finalize()


@app.post("/api/repo/files", response_model=FileListResponse)
def repo_files(payload: RepoRequest) -> dict:
    try:
        return list_repo_files(payload.repo_url)
    except RepoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/api/repo/search", response_model=SearchResponse)
def repo_search(payload: SearchRequest) -> dict:
    try:
        return search_repo(
            payload.repo_url,
            payload.question,
            top_k=payload.top_k,
            mode=payload.mode,
        )
    except RepoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/api/repo/answer", response_model=AnswerResponse)
def repo_answer(payload: SearchRequest, request: Request) -> dict:
    reservation = _reserve_model_calls(request, 1)
    try:
        with reservation_scope(reservation):
            result = answer_repo(
                payload.repo_url,
                payload.question,
                top_k=payload.top_k,
                mode=payload.mode,
            )
    except RepoError as exc:
        _finalize_answer_reservation(reservation)
        _log_exception_outcome(exc)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        _finalize_answer_reservation(reservation)
        _log_exception_outcome(exc)
        raise
    _finalize_answer_reservation(reservation, result)
    _log_answer_outcome(
        "ok", provider=_provider_from_result(result), status=200
    )
    return result


def _ndjson(events: Iterator[dict[str, Any]]) -> Iterator[str]:
    for event in events:
        yield json.dumps(event) + "\n"


@app.post("/api/repo/answer/stream")
def repo_answer_stream(payload: SearchRequest, request: Request) -> StreamingResponse:
    reservation = _reserve_model_calls(request, 1)

    def limited_answer(
        repo_url: str,
        question: str,
        top_k: int = TOP_K_DEFAULT,
        mode: str = "simple",
        progress: Any = None,
    ) -> dict:
        try:
            with reservation_scope(reservation):
                result = answer_repo(
                    repo_url,
                    question,
                    top_k=top_k,
                    mode=mode,
                    progress=progress,
                )
        except Exception as exc:
            _finalize_answer_reservation(reservation)
            _log_exception_outcome(exc)
            raise
        _finalize_answer_reservation(reservation, result)
        _log_answer_outcome(
            "ok", provider=_provider_from_result(result), status=200
        )
        return result

    events = stream_answer_events(
        payload.repo_url,
        payload.question,
        top_k=payload.top_k,
        answer_fn=limited_answer,
        mode=payload.mode,
    )
    return StreamingResponse(
        _ndjson(events),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/repo/compare", response_model=CompareResponse)
def repo_compare(payload: CompareRequest, request: Request) -> dict:
    reservation = _reserve_model_calls(
        request, COMPARE_MODEL_CALLS, compare=True
    )
    try:
        with reservation_scope(reservation):
            result = compare_repo(
                payload.repo_url,
                payload.question,
                top_k=payload.top_k,
            )
    except RepoError as exc:
        _finalize_compare_reservation(reservation)
        _log_exception_outcome(exc)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        _finalize_compare_reservation(reservation)
        _log_exception_outcome(exc)
        raise
    _finalize_compare_reservation(reservation, result)
    _log_comparison_outcome(result)
    return result


@app.post("/api/repo/compare/stream")
def repo_compare_stream(payload: CompareRequest, request: Request) -> StreamingResponse:
    reservation = _reserve_model_calls(
        request, COMPARE_MODEL_CALLS, compare=True
    )

    def limited_compare(
        repo_url: str,
        question: str,
        top_k: int = TOP_K_DEFAULT,
        progress: Any = None,
    ) -> dict:
        try:
            with reservation_scope(reservation):
                result = compare_repo(
                    repo_url,
                    question,
                    top_k=top_k,
                    progress=progress,
                )
        except Exception as exc:
            _finalize_compare_reservation(reservation)
            _log_exception_outcome(exc)
            raise
        _finalize_compare_reservation(reservation, result)
        _log_comparison_outcome(result)
        return result

    events = stream_compare_events(
        payload.repo_url,
        payload.question,
        top_k=payload.top_k,
        compare_fn=limited_compare,
    )
    return StreamingResponse(
        _ndjson(events),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/repo/quota", response_model=QuotaResponse)
def repo_quota(request: Request) -> dict[str, int]:
    used, limit, remaining = limiter.quota(get_visitor_ip(request))
    return {"used": used, "limit": limit, "remaining": remaining}


@app.get("/api/repo/model", response_model=ActiveModelResponse)
def repo_model() -> dict[str, str]:
    model, provider = get_active_model_info()
    return {"model": model, "provider": provider}


@app.get("/api/repo/compare/demos", response_model=SavedCompareList)
def repo_compare_demos() -> dict:
    return {"demos": load_saved_comparisons()}
