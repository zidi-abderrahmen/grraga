"""FastAPI app for the GitHub Repository RAG Assistant."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .answer import answer_repo, stream_answer_events
from .repo import MAX_URL_LENGTH, RepoError, list_repo_files
from .search import (
    MAX_QUESTION_LENGTH,
    TOP_K_DEFAULT,
    TOP_K_MAX,
    search_repo,
)

app = FastAPI(title="GitHub Repository RAG Assistant")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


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
def repo_answer(payload: SearchRequest) -> dict:
    try:
        return answer_repo(
            payload.repo_url,
            payload.question,
            top_k=payload.top_k,
            mode=payload.mode,
        )
    except RepoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def _ndjson(events: Iterator[dict[str, Any]]) -> Iterator[str]:
    for event in events:
        yield json.dumps(event) + "\n"


@app.post("/api/repo/answer/stream")
def repo_answer_stream(payload: SearchRequest) -> StreamingResponse:
    events = stream_answer_events(
        payload.repo_url,
        payload.question,
        top_k=payload.top_k,
        answer_fn=answer_repo,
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
