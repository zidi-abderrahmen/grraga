"""GitHub repo URL validation and file listing (read-only API calls)."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

GITHUB_API = "https://api.github.com"
MAX_URL_LENGTH = 300
MAX_REPO_SIZE_KB = 20_000  # 20 MB
MAX_FILES = 500
REQUEST_TIMEOUT_SECONDS = 15
_GITHUB_HOSTS = {"github.com", "api.github.com", "raw.githubusercontent.com"}

_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


class RepoError(Exception):
    status_code = 400


class InvalidRepoUrl(RepoError):
    status_code = 400


class RepoNotFound(RepoError):
    status_code = 404


class RepoTooLarge(RepoError):
    status_code = 413


class TooManyFiles(RepoError):
    status_code = 413


class GitHubAPIError(RepoError):
    status_code = 502


def parse_repo_url(repo_url: str) -> tuple[str, str]:
    """Return (owner, repo) for a public github.com repo URL."""
    if not isinstance(repo_url, str):
        raise InvalidRepoUrl("Repository URL must be text.")
    url = repo_url.strip()
    if not url or len(url) > MAX_URL_LENGTH:
        raise InvalidRepoUrl(
            f"Paste a GitHub repo URL (max {MAX_URL_LENGTH} characters)."
        )

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        raise InvalidRepoUrl(
            "Bad link: use a full https://github.com/owner/repo link."
        )
    if parsed.query or parsed.fragment:
        raise InvalidRepoUrl(
            "Bad link: remove query strings or fragments from the URL."
        )

    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2:
        raise InvalidRepoUrl(
            "Bad link: use the repository root link, "
            "https://github.com/owner/repo (no extra path)."
        )

    owner, repo = parts
    if repo.endswith(".git"):
        repo = repo[:-4]

    if (
        not owner
        or not repo
        or owner in {".", ".."}
        or repo in {".", ".."}
        or not _NAME_RE.match(owner)
        or not _NAME_RE.match(repo)
    ):
        raise InvalidRepoUrl(
            "Bad link: invalid GitHub owner or repository name."
        )
    return owner, repo


def _github_headers(url: str, accept: str | None = None) -> dict[str, str]:
    """Build headers for GitHub, adding GITHUB_TOKEN only for GitHub hosts."""
    headers = {"User-Agent": "github-repo-rag-assistant"}
    if accept:
        headers["Accept"] = accept
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if token and host in _GITHUB_HOSTS:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _request_json(url: str) -> Any:
    request = urllib.request.Request(
        url,
        headers=_github_headers(url, accept="application/vnd.github+json"),
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise RepoNotFound(
                "Repository not found or private. Only public repositories "
                "are supported; check the link and try again."
            ) from exc
        if exc.code in {403, 429}:
            raise GitHubAPIError(
                "GitHub API rate limit reached. Try again later."
            ) from exc
        raise GitHubAPIError(f"GitHub API returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise GitHubAPIError("Could not reach the GitHub API.") from exc

    if not isinstance(data, (dict, list)):
        raise GitHubAPIError("Unexpected response from the GitHub API.")
    return data


def get_latest_commit_sha(
    owner: str,
    repo: str,
    fetch_json: Callable[[str], Any] = _request_json,
) -> str:
    """Return the latest commit SHA on the repository's default branch."""
    data = fetch_json(f"{GITHUB_API}/repos/{owner}/{repo}/commits?per_page=1")
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise GitHubAPIError("Could not read the latest commit from GitHub.")
    sha = data[0].get("sha")
    if not isinstance(sha, str) or not sha:
        raise GitHubAPIError("GitHub API did not return a commit SHA.")
    return sha


def list_repo_files(
    repo_url: str,
    fetch_json: Callable[[str], Any] = _request_json,
) -> dict[str, Any]:
    """Validate a public repo and return a limited list of its files."""
    owner, repo = parse_repo_url(repo_url)

    meta = fetch_json(f"{GITHUB_API}/repos/{owner}/{repo}")
    if not isinstance(meta, dict):
        raise GitHubAPIError("Unexpected repository details from the GitHub API.")
    if meta.get("private") or meta.get("visibility") == "private":
        raise RepoNotFound(
            "This repository is private. Only public repositories are supported."
        )

    size_kb = meta.get("size", 0)
    if isinstance(size_kb, (int, float)) and size_kb > MAX_REPO_SIZE_KB:
        raise RepoTooLarge(
            f"Repository is too large (limit {MAX_REPO_SIZE_KB // 1000} MB). "
            "Try a smaller repository."
        )

    branch = meta.get("default_branch")
    if not isinstance(branch, str) or not branch:
        raise GitHubAPIError("GitHub API did not return a default branch.")

    quoted_branch = urllib.parse.quote(branch, safe="")
    tree = fetch_json(
        f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/{quoted_branch}?recursive=1"
    )
    if not isinstance(tree, dict):
        raise GitHubAPIError("Unexpected file list from the GitHub API.")
    if tree.get("truncated"):
        raise TooManyFiles(
            f"Repository has more than {MAX_FILES} files (limit {MAX_FILES}). "
            "Try a smaller repository."
        )

    entries = tree.get("tree", [])
    if not isinstance(entries, list):
        raise GitHubAPIError("Unexpected file list from the GitHub API.")

    files = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("type") != "blob":
            continue
        path = entry.get("path")
        size = entry.get("size", 0)
        if not isinstance(path, str) or not path:
            continue
        files.append({"path": path, "size": size if isinstance(size, int) else 0})

    if len(files) > MAX_FILES:
        raise TooManyFiles(
            f"Repository has more than {MAX_FILES} files (limit {MAX_FILES}). "
            "Try a smaller repository."
        )

    files.sort(key=lambda item: item["path"])
    return {
        "owner": owner,
        "repo": repo,
        "default_branch": branch,
        "file_count": len(files),
        "files": files,
    }
