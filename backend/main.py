"""FastAPI app for the GitHub Repository RAG Assistant."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .repo import MAX_URL_LENGTH, RepoError, list_repo_files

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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/repo/files", response_model=FileListResponse)
def repo_files(payload: RepoRequest) -> dict:
    try:
        return list_repo_files(payload.repo_url)
    except RepoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
