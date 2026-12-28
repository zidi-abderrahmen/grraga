"""FastAPI app for the GitHub Repository RAG Assistant."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .repo import MAX_URL_LENGTH, RepoError, list_repo_files
from .search import (
    MAX_QUESTION_LENGTH,
    TOP_K_DEFAULT,
    TOP_K_MAX,
    search_repo,
)

app = FastAPI(title="GitHub Repository RAG Assistant")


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


class SearchResult(BaseModel):
    path: str
    start_line: int
    end_line: int
    score: float
    text: str


class SearchResponse(BaseModel):
    owner: str
    repo: str
    default_branch: str
    file_count: int
    chunk_count: int
    warnings: list[str]
    results: list[SearchResult]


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
        return search_repo(payload.repo_url, payload.question, top_k=payload.top_k)
    except RepoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
