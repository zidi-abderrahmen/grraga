# GitHub Repository RAG Assistant

<p align="center">
  <strong>Understand any public GitHub codebase through natural-language questions.</strong>
</p>

> A full-stack **Retrieval-Augmented Generation (RAG)** assistant that turns a public GitHub repository into a queryable knowledge base. Ask natural-language questions and receive answers grounded in the source code, with exact file paths and line numbers.

<p align="center">
  <a href="https://grraga-frontend.zd-abderrahmen.workers.dev/">🔗 Live Demo</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black" alt="React" />
  <img src="https://img.shields.io/badge/TypeScript-strict-3178C6?logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/Tailwind-v4-06B6D4?logo=tailwindcss&logoColor=white" alt="Tailwind" />
  <img src="https://img.shields.io/badge/Tree--sitter-Python-2F855A" alt="Tree-sitter" />
  <img src="https://img.shields.io/badge/fastembed-bge--small-FF6F00" alt="fastembed" />
  <img src="https://img.shields.io/badge/LLM-Groq-000000" alt="Groq" />
  <img src="https://img.shields.io/badge/Deploy-Cloudflare%20Pages-F38020?logo=cloudflare" alt="Cloudflare" />
  <img src="https://img.shields.io/badge/Deploy-Render-46E3B7?logo=render" alt="Render" />
</p>

**GRRAGA (GitHub Repository RAG Assistant)** is a web application that ingests a public GitHub repository, splits its source code into language-aware chunks, generates local `bge-small` embeddings, and stores them in an in-memory vector index. It then answers user questions using a free LLM provider (Groq, with OpenRouter as a fallback).

The application consists of a **React + TypeScript frontend** deployed on Cloudflare Pages and a **FastAPI backend** deployed on Render. It supports both single-answer queries and side-by-side **simple vs. code-aware** chunking comparisons, alongside pre-built repository demos.

### What it delivers

- **Repository ingestion from a URL** — resolves the default branch and commit, downloads files via the GitHub API, applies size and file-count limits, and reports skipped files as warnings.
- **Code-aware chunking** — Python files are split with Tree-sitter into function/class-level chunks; other languages fall back to line-based splitting. A "simple" mode is retained for comparison.
- **Local embeddings** — `fastembed` / `bge-small-en-v1.5`, cached on disk; no embedding API calls.
- **Retrieval + generation** — top-k chunk retrieval with cosine similarity, context construction, and streaming answers with per-chunk source attribution.
- **Compare mode** — runs both splitting strategies side by side over NDJSON streaming, keeping the other side visible if either fails.
- **Saved demos** — pre-built indexes for `pallets/markupsafe` and `zidi-abderrahmen/tawsil-food` load with no GitHub calls.
- **Visitor quotas** — in-memory per-visitor daily limits keyed on `CF-Connecting-IP`, plus a global daily safety cap; a read-only quota endpoint feeds the UI.

### Why it matters

Reading an unfamiliar codebase is slow. GRRAGA lets a developer (or reviewer) ask targeted questions — "where is X defined?", "how does Y flow?" — and get answers grounded in the actual source, with citations, instead of hallucinated summaries.

---

## Table of Contents

<!-- Keep this list in sync with the section headings below. -->

- [Overview](#overview)
- [Features](#features)
- [Screenshots](#screenshots)
- [Tech Stack](#tech-stack)
- [Architecture](#architecture)
- [RAG Pipeline](#rag-pipeline)
- [Project Structure](#project-structure)
- [API Reference](#api-reference)
- [Data Management](#data-management)
- [Installation](#installation)
- [Environment Setup](#environment-setup)
- [Running Locally](#running-locally)
- [Usage Guide](#usage-guide)
- [Testing](#testing)
- [Build & Deployment](#build--deployment)
- [Performance & Security Considerations](#performance--security-considerations)
- [Known Limitations](#known-limitations)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)
- [Author](#author)

---

## Overview

GRRAGA is a single-application full-stack project: a React/TypeScript frontend and a FastAPI backend. The frontend collects a repository URL and a question and renders streaming answers; the backend performs ingestion, chunking, embedding, retrieval, and LLM generation.

**What it delivers**

- A **repository-aware Q&A experience** with citations (file path + line range, score, chunk text).
- A **comparison mode** that contrasts simple line splitting against Tree-sitter code-aware splitting.
- **Streaming progress** over NDJSON for both single and compare flows.
- **Pre-built demo indexes** so the app is usable without GitHub API access.
- **Transparent limits and errors** — bad links, private repos, size limits, daily quotas, and provider failures are surfaced as clear messages.

**Why it matters**

Repository content is treated as data, never executed. Chunking is code-aware where implemented, and every answer is backed by retrieved source chunks rather than model memory.

---

## Features

### Repository Integration

| Area | Description |
| --- | --- |
| **URL input** | Accepts a public GitHub repository URL; resolves owner/repo, default branch, and commit SHA. |
| **File discovery** | Lists repository files via the GitHub API with size and count limits. |
| **Filtering** | Skips oversized files (>200 KB each) and total text beyond 3 MB; reports skipped files as warnings. |
| **Private repos** | Rejected with a clear error. |

### Repository Processing

- Sequential raw file downloads with per-file size caps.
- Text decoding with fallback handling; binary/undecodable files are skipped and reported.
- New repositories over 150 chunks are rejected before embedding (413) unless a pre-built index exists.

### Retrieval-Augmented Generation

- **Two chunking strategies**: simple line-based and code-aware (Tree-sitter Python).
- **Local embeddings** with `fastembed` (`bge-small-en-v1.5`).
- **Cosine-similarity top-k retrieval** with configurable `top_k` (1–20, default 5).
- **Context construction** and LLM prompt assembly with source attribution.

### AI-Powered Chat

- Single-answer streaming (`/api/repo/answer/stream`) and non-streaming (`/api/repo/answer`).
- Compare mode streaming (`/api/repo/compare/stream`) and non-streaming (`/api/repo/compare`).
- Provider chain: Groq first, OpenRouter free model as fallback on 429/failure.
- Active model info endpoint surfaced in the UI before the first question.

### Conversation Management

- Conversation turns held in React state with per-turn streaming progress, result, and error.
- Input cleared after a valid submit.
- Daily quota display ("Today's calls: used / limit · remaining") refreshed on load and after each compare.

### User Interface

- GRRAGA branding, saved demo buttons, compare progress, and a "How it works" section.
- Responsive layout with mobile breakpoints.
- TypeScript with strict mode and discriminated-union API types.

### Platform Capabilities

- CI workflow running backend `unittest` (90 tests, mocked chat only) and frontend `npm ci && npm run build`.
- Read-only safety: quota endpoint returns only `used`/`limit`/`remaining`; model endpoint returns only `model`/`provider`.
- Trusted IP resolution via `CF-Connecting-IP` (X-Forwarded-For ignored).

---

## Screenshots

A look at the current application experience across desktop and mobile layouts.

### Desktop

<!-- Desktop screenshots retain their original 1878 × 1008 aspect ratio and are displayed vertically. -->

**Home**

<img src="./docs/screenshots/home-page-desktop.png" alt="GRRAGA desktop home page" width="750" />

**Compare**

<img src="./docs/screenshots/compare-page-desktop.png" alt="GRRAGA desktop compare page" width="750" />

**How it works**

<img src="./docs/screenshots/how-its-work-desktop.png" alt="GRRAGA desktop how it works page" width="750" />

### Mobile

<!-- Each mobile screenshot fills one equal-width column while preserving its original aspect ratio. -->
<table width="100%">
  <thead>
    <tr>
      <th width="33.33%">Home</th>
      <th width="33.33%">Compare</th>
      <th width="33.33%">How it works</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="33.33%"><img src="./docs/screenshots/home-page-mobile.png" alt="GRRAGA mobile home page" width="100%" /></td>
      <td width="33.33%"><img src="./docs/screenshots/compare-page-mobile.png" alt="GRRAGA mobile compare page" width="100%" /></td>
      <td width="33.33%"><img src="./docs/screenshots/how-its-work-mobile.png" alt="GRRAGA mobile how it works page" width="100%" /></td>
    </tr>
  </tbody>
</table>

---

## Tech Stack

The project uses the following technologies across its frontend, backend, AI pipeline, and deployment workflow.

| Layer | Technology |
| --- | --- |
| **Frontend** | React 19, TypeScript (strict), Vite 6, Tailwind CSS v4 |
| **Backend** | FastAPI, Python 3.12, Uvicorn |
| **Parsing** | Tree-sitter, tree-sitter-python |
| **Embeddings** | fastembed (bge-small-en-v1.5) |
| **LLM** | Groq (primary), OpenRouter (fallback) |
| **GitHub** | GitHub REST API (file tree + raw content) |
| **Testing** | Python unittest (backend), tsc + vite build (frontend) |
| **Containerization** | Render (backend), Cloudflare Pages (frontend) |
| **CI/CD** | GitHub Actions |

---

## Architecture

The following overview describes how the main application components work together.

The system is a two-tier web app: a React SPA talks to a FastAPI backend over REST/NDJSON. The backend owns ingestion, indexing, retrieval, and LLM calls; the frontend owns UI state and streaming consumption.

- **Frontend** (`frontend/`) — React 19 + TypeScript, feature-oriented structure under `src/features/repository-assistant/`, Tailwind v4.
- **Backend** (`backend/`) — FastAPI app (`main.py`) exposing `/api/repo/*` endpoints; services in `repo.py`, `chunking.py`, `embeddings.py`, `search.py`, `answer.py`, `llm.py`, `limits.py`.
- **Persistence** — in-memory indexes with disk cache under `.cache/indexes/`; pre-built indexes under `backend/prebuilt_indexes/`.
- **Deployment** — backend on Render free (`render.yaml`), frontend on Cloudflare Pages; CORS restricted to configured origin.

### Key Design Decisions

- **Code-aware chunking for Python only**, with simple line splitting as the baseline and fallback for parse errors.
- **Local embeddings** to avoid embedding API costs and latency.
- **Visitor quotas keyed on `CF-Connecting-IP`**, never `X-Forwarded-For`, to prevent spoofing.
- **Streaming over NDJSON** for progress UX; reservations finalize only after a successful model call.
- **No real LLM calls in tests** — chat is injected/mocked.

```mermaid
flowchart LR
  U[User] --> F[React Frontend]
  F -->|REST/NDJSON| B[FastAPI Backend]
  B --> G[GitHub API]
  B --> E[fastembed bge-small]
  B --> L[Groq / OpenRouter]
  B --> C[(In-memory + disk index)]
```

---

## RAG Pipeline

The pipeline is split into three stages: repository ingestion, retrieval, and response generation.

### Repository Ingestion Flow

1. Parse and validate the repository URL (`MAX_URL_LENGTH`).
2. Resolve default branch and commit SHA via GitHub API.
3. List files; apply per-file (200 KB) and total (3 MB) text limits; collect warnings for skipped files.
4. Reject new repos over 150 chunks before embedding (413); pre-built demos are exempt.
5. Download files sequentially; decode text; skip undecodable/binary files (reported as warnings).
6. Chunk with selected strategy (simple or code-aware).
7. Embed chunks with `bge-small`; cache index to disk.

### Query and Retrieval Flow

1. Embed the user question.
2. Retrieve top-k chunks by cosine similarity.
3. Build prompt context from retrieved chunks with source labels.

### Response Generation

1. Call Groq (primary); fall back to OpenRouter on 429/failure.
2. Stream answer text and usage back over NDJSON with progress events.
3. Return answer, finish reason, token usage, cited chunks, model/provider.

---

## Project Structure

```
grraga/
├── backend/
│   ├── main.py                 # FastAPI app + routes
│   ├── answer.py               # answer/compare orchestration + streaming
│   ├── chunking.py             # simple + Tree-sitter code-aware splitting
│   ├── embeddings.py           # fastembed bge-small
│   ├── search.py               # retrieval
│   ├── repo.py                 # GitHub ingestion
│   ├── llm.py                  # Groq/OpenRouter client
│   ├── limits.py               # visitor quotas
│   ├── eval_retrieval.py       # offline retrieval eval
│   ├── download_model.py       # model prefetch at build
│   ├── prebuilt_indexes/       # shipped demo indexes
│   ├── prebuilt_compare/       # saved compare results
│   └── tests/                  # unittest suite (90 tests)
├── frontend/
│   ├── src/                    # React + TS app
│   ├── public/                 # static assets
│   ├── wrangler.jsonc          # Cloudflare config
│   └── package.json
├── docs/
│   └── screenshots/            # UI screenshots
├── .github/workflows/ci.yml    # CI
├── render.yaml                 # Render blueprint
├── .env.example                # backend env template
└── STATE.md                    # project state
```

---

## API Reference

The backend exposes the following HTTP endpoints:

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | Health check |
| POST | `/api/repo/files` | List repository files |
| POST | `/api/repo/search` | Retrieve chunks for a question |
| POST | `/api/repo/answer` | Single answer (non-streaming) |
| POST | `/api/repo/answer/stream` | Single answer (NDJSON stream) |
| POST | `/api/repo/compare` | Compare simple vs code-aware (non-streaming) |
| POST | `/api/repo/compare/stream` | Compare (NDJSON stream) |
| GET | `/api/repo/quota` | Visitor quota (`used`, `limit`, `remaining`) |
| GET | `/api/repo/model` | Active model (`model`, `provider`) |
| GET | `/api/repo/compare/demos` | Saved demo comparisons |

---

## Data Management

- **Indexes** are held in memory per process and persisted to `.cache/indexes/` for reload speed (disk reload ~0.6s vs cold indexing ~215s).
- **Pre-built indexes** ship for two demo repos; they load with no GitHub calls.
- **Saved compare results** live in `backend/prebuilt_compare/`.
- **No database** — all state is in-memory or file-cached; quotas reset on process restart (UTC midnight).

---

## Installation

Follow these steps to set up the project locally.

**Prerequisites**

- Python 3.12+
- Node.js 22+
- (Optional) GitHub token for higher rate limits

```bash
git clone git@github.com:zidi-abderrahmen/grraga.git
cd grraga

# Backend
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
python -m backend.download_model

# Frontend
cd frontend
npm ci
```

---

## Environment Setup

Configure the backend and frontend environment variables before running the application.

Backend (root `.env`):

| Variable | Purpose | Required |
| --- | --- | --- |
| `GROQ_API_KEY` | Groq API key | Yes (for live answers) |
| `GROQ_MODEL` | Groq model id | Yes |
| `OPENROUTER_API_KEY` | OpenRouter fallback key | No |
| `OPENROUTER_MODEL` | OpenRouter model id | No |
| `GROQ_FAKE_429` | Fake Groq 429 for local testing | No |
| `GITHUB_TOKEN` | Read-only GitHub access | No |
| `FRONTEND_ORIGIN` | Allowed CORS origin in prod | No (dev) |

Frontend (`frontend/.env` or `.env.local`):

| Variable | Purpose | Required |
| --- | --- | --- |
| `VITE_API_BASE_URL` | Backend base URL | Yes (prod) |

Never commit real keys. Use placeholders.

---

## Running Locally

Start the backend and frontend in separate terminal sessions.

```bash
# Backend (from repo root)
uvicorn backend.main:app --host 0.0.0.0 --port 8000

# Frontend (from frontend/)
npm run dev   # http://localhost:5173
```

API docs (FastAPI auto-docs) available at `http://localhost:8000/docs`.

---

## Usage Guide

Once the application is running, use the following workflow to explore a repository.

1. Open the frontend.
2. Paste a public GitHub repository URL (or pick a saved demo).
3. Wait for indexing to complete (progress shown).
4. Type a question about the codebase.
5. Read the answer with cited file/line sources.
6. Optionally run Compare mode to contrast simple vs code-aware chunking.

Example questions: "Where is the retry logic defined?", "How does the quota limiter resolve the visitor IP?"

---

## Testing

Run the backend test suite and the frontend type-check/build to verify your changes.

Backend (90 tests, mocked chat, no real LLM calls):

```bash
python -m unittest discover -s backend/tests -v
```

Frontend type-check + build:

```bash
cd frontend && npm run build
```

---

## Build & Deployment

The current deployment setup separates the frontend and backend:

- **Backend**: Render free via `render.yaml` (`pip install ... && python -m backend.download_model` build, `uvicorn` start). Health check at `/health`.
- **Frontend**: Cloudflare Pages; set `VITE_API_BASE_URL` in Pages env vars. Config in `frontend/wrangler.jsonc`, `public/_redirects`, `public/_headers`.
- **CI**: `.github/workflows/ci.yml` runs backend tests and frontend build on push/PR with empty keys.

---

## Performance & Security Considerations

Performance and security considerations currently implemented in the project are outlined below.

### Performance

- Disk-cached indexes for fast reload.
- Local embeddings (no network round-trip).
- Streaming responses for perceived latency.
- New repos over 150 chunks rejected before embedding to bound cost.

### Security

- API keys stay server-side in `.env`; never committed.
- `GITHUB_TOKEN` sent only to GitHub hosts, never logged/returned.
- Private repos rejected.
- Visitor IP from `CF-Connecting-IP` only; `X-Forwarded-For` ignored (anti-spoofing).
- Input validation via Pydantic (`min_length`, `max_length`, `top_k` bounds).
- CORS restricted to configured origin in production.

---

## Known Limitations

The following limitations are known in the current implementation:

- Code-aware chunking implemented for Python only; Java/JavaScript fall back to simple splitting.
- Stale/old-version chunks may be retrieved; no version/recency preference.
- Answers and token totals vary between runs.
- Daily limits are in-memory per process (reset on restart, not shared across workers).
- OpenRouter fallback requires both `OPENROUTER_API_KEY` and `OPENROUTER_MODEL`.
- Cold indexing of large repos is slow on Render free (CPU embedding).
- System Node/npm not installed in this environment; frontend build verified via temp Node.

---

## Roadmap

The roadmap separates completed work from planned improvements. Items below the completed milestones are **future goals**, not features currently available in the application.

- [x] CI workflow + endpoint safety checks
- [x] Active model endpoint + quota display
- [x] Streaming compare with NDJSON
- [x] TypeScript migration (strict)
- [x] Tailwind v4 migration
- [ ] Code-aware chunking for Java (Tree-sitter)
- [ ] Code-aware chunking for JavaScript
- [ ] Version/recency preference in retrieval
- [ ] Hybrid search / reranking evaluation
- [ ] Expand Tree-sitter code-aware chunking to additional programming languages
- [ ] Improve retrieval quality with metadata-aware filtering and repository-version awareness
- [ ] Add persistent conversation history and repository session management
- [ ] Explore user-provided LLM API keys and additional model providers
- [ ] Improve indexing feedback with clearer progress details and processing diagnostics
- [ ] Add broader evaluation datasets and retrieval-quality benchmarks

---

## Contributing

Contributions and improvements are welcome. To keep changes consistent with the project, follow this workflow:

1. Fork and create a feature branch.
2. Follow existing conventions (feature folders, strict TS, Tailwind utilities).
3. Run quality gates: `python -m unittest discover -s backend/tests` and `cd frontend && npm run build`.
4. Open a PR describing change, motivation, and testing.

---

## License


Distributed under the **MIT License**. See the [`LICENSE`](./LICENSE) file for the full license text.
Copyright (c) 2026 **Zidi Abderrahmen**

---

## Author


**Zidi Abderrahmen**

- GitHub: https://github.com/zidi-abderrahmen
- Email: zd.abderrahmen@gmail.com

If you find GRRAGA useful, consider giving the repository a ⭐. Your support is appreciated.
