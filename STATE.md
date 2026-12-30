# STATE.md

Done: step 3 - Groq answer endpoint (`POST /api/repo/answer`) with chunk-only/not-enough prompt (also forbids claims about code not provided, including similar other tables), `[n]` citations mapped to file/line chunks shown below the answer, 1000-token output limit with ~3000-token prompt budget (~4000 total), `finish_reason` check with cut-off warning, Groq usage tokens logged and shown, clear 429 message, and `GROQ_MODEL`/`GROQ_API_KEY` in `.env` (`.env.example` added, no OpenRouter). React page shows the answer, usage tokens, used chunks, indexing source, and separate download/chunking/embedding timings. Index is saved to `.cache/indexes/` keyed by owner, repo, and commit; restart loads from disk without re-indexing. Tests pass (36).

Next: step 4 - code-aware chunking with Tree-sitter (Python first), keeping the current search/answer flow.

Known problems:
- Stale/old-version chunks can be retrieved: a chunk showing `create_orders` with only two parameters is not from the newest migration, which includes `p_idempotency_key`. Search has no version/recency preference for duplicate or superseded definitions.
- RLS answers still overgeneralize slightly; prompt wording reduces this but cannot guarantee it. Keep RLS overgeneralization as a test case for step 8.
- Token quota is the tighter limit: at ~2,600 tokens per question, a 200K daily token limit is roughly 75 questions; tokens run out before request limits.
- OpenRouter fallback is not implemented yet.
- No live Groq call was made here because `GROQ_API_KEY` is empty; tests use a mocked/injected chat function. Add a real key to `.env`.
- Cold indexing of `zidi-abderrahmen/tawsil-food` took 214.88s total (download 68.94s, chunking 0.011s, embedding 145.92s); disk reload took 0.63s. Sequential raw file downloads and CPU embedding are slow on Render free.
- Splitting is simple fixed-size lines, not code-aware Tree-sitter chunking yet.
- Limits still exist for very large repos (200 KB/file, 3 MB total text) and new repos over 150 chunks are rejected before embedding with a 413 message; pre-built demo indexes are exempt. Anything skipped during download is reported as a warning.
- System Node/npm is not installed; frontend build was verified using temporary Node in `/tmp/opencode/node/bin`.
- Production API URL is set via `frontend/.env` (gitignored, render URL) and localhost via `frontend/.env.local` (gitignored); `frontend/.env.example` has a placeholder. Cloudflare Pages config ready (`frontend/wrangler.toml`, `public/_redirects`, `public/_headers`); add `VITE_API_BASE_URL` in Pages env vars since `.env` is not committed. Backend CORS currently allows all origins.
- `GITHUB_TOKEN` is sent only to GitHub hosts and never logged/returned; keep it set on Render. Private repos are rejected. Demo repos `zidi-abderrahmen/tawsil-food` (5.3 MB gzip) and `pallets/markupsafe` (81 chunks) are pre-built in `backend/prebuilt_indexes/` and load with no GitHub calls; frontend has a button for each. Other repos still need GitHub API/raw access.
- Embedding model is cached in `.cache/fastembed` and downloaded at build time via `python -m backend.download_model` (configured in `render.yaml`; update the existing Render service build command if not using the blueprint). UI shows streaming indexing progress (`POST /api/repo/answer/stream`, NDJSON). Tests pass (49).
