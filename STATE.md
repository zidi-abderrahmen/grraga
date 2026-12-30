# STATE.md

Done: step 6 - compare mode: one question runs Simple and Code-aware answers side by side (answers, retrieved chunks, symbol names, token counts), stacked vertically on phones via CSS. Live comparisons use two model calls and isolate per-side failures, so a 429 on one side still shows the other. GET `/api/repo/compare/demos` loads 3 saved markupsafe comparisons (`backend/prebuilt_compare/markupsafe_demo.json`, saved 2026-12-30, model `openai/gpt-oss-120b`) without calling Groq. Prior step 5 Python code-aware chunking retained; `pallets/markupsafe` prebuilt in both modes. Tests pass (61).

Next: code-aware chunking for Java with Tree-sitter, then JavaScript.

Known problems:
- Stale/old-version chunks can be retrieved: a chunk showing `create_orders` with only two parameters is not from the newest migration, which includes `p_idempotency_key`. Search has no version/recency preference for duplicate or superseded definitions.
- RLS answers still overgeneralize slightly; prompt wording reduces this but cannot guarantee it. Keep RLS overgeneralization as a test case for step 8.
- Answers/token totals vary between runs: with unchanged simple splitting on `markupsafe`, token total went from 6,974 to 7,735, so the `striptags` mistake disappearing may be chance rather than a confirmed fix. `Markup.format` is a reliable code-aware example (simple chunks mixed two classes and lost both times). Code-aware still ranks `escape` fourth; leave it for now and re-check in step 8.
- Token quota is the tighter limit: at ~2,600 tokens per question, a 200K daily token limit is roughly 75 questions; tokens run out before request limits.
- OpenRouter fallback is not implemented yet.
- Tests still use a mocked/injected chat function and never call real LLM APIs. Saved compare results were generated with a real `.env` Groq key (one 429 occurred during generation and succeeded on retry); compare mode now keeps the other side visible if either call hits a 429.
- Cold indexing of `zidi-abderrahmen/tawsil-food` took 214.88s total (download 68.94s, chunking 0.011s, embedding 145.92s); disk reload took 0.63s. Sequential raw file downloads and CPU embedding are slow on Render free.
- Code-aware splitting is implemented for Python only; Java, JavaScript, and other languages fall back to simple line splitting. Python parse errors also fall back to simple splitting.
- Limits still exist for very large repos (200 KB/file, 3 MB total text) and new repos over 150 chunks are rejected before embedding with a 413 message; pre-built demo indexes are exempt. Anything skipped during download is reported as a warning.
- System Node/npm is not installed; frontend build was verified using temporary Node in `/tmp/opencode/node/bin`.
- Production API URL is set via `frontend/.env` (gitignored, render URL) and localhost via `frontend/.env.local` (gitignored); `frontend/.env.example` has a placeholder. Cloudflare Pages config ready (`frontend/wrangler.toml`, `public/_redirects`, `public/_headers`); add `VITE_API_BASE_URL` in Pages env vars since `.env` is not committed. Backend CORS currently allows all origins.
- `GITHUB_TOKEN` is sent only to GitHub hosts and never logged/returned; keep it set on Render. Private repos are rejected. Demo repos `zidi-abderrahmen/tawsil-food` (5.3 MB gzip, simple index; code-aware falls back to it since it has no Python files) and `pallets/markupsafe` (simple 81 chunks + code-aware 100 chunks) are pre-built in `backend/prebuilt_indexes/` and load with no GitHub calls; frontend has a button for each. Other repos still need GitHub API/raw access.
- Embedding model is cached in `.cache/fastembed` and downloaded at build time via `python -m backend.download_model` (configured in `render.yaml`; update the existing Render service build command if not using the blueprint). UI shows streaming compare progress (`POST /api/repo/compare/stream`, NDJSON); single-mode streaming remains at `/api/repo/answer/stream`. Tests pass (61).
