# STATE.md

Done: step 2 - fixed-size line chunking (40 lines, file paths and line ranges), fastembed bge-small (`BAAI/bge-small-en-v1.5`) embeddings, in-memory one-repo index cache, and `POST /api/repo/search` top-k search; React page shows matching chunks with file:line ranges and index warnings. Raised limits (200 KB/file, 3 MB total, 3000 chunks) so `zidi-abderrahmen/tawsil-food` indexes all 241 text files (1433 chunks, 156 in `supabase/`, including `supabase/migrations/20261119120000_create_orders.sql`); every skipped/truncated file now produces a warning shown on screen. Tests pass (26).

Next: step 3 - generate answers with file/line citations from retrieved chunks (Groq first, OpenRouter backup), with no real LLM calls in tests.

Known problems:
- Splitting is simple fixed-size lines, not code-aware Tree-sitter chunking yet.
- Limits still exist for very large repos (200 KB/file, 3 MB total text, 3000 chunks); anything dropped is now reported as a warning instead of silently skipped.
- First search downloads the bge-small model (~67 MB) via fastembed, so cold start is slow; only the latest repo index is cached in memory.
- System Node/npm is not installed; frontend build and dev server were verified using a temporary Node in `/tmp/opencode/node/bin`.
- Production frontend API URL/CORS is not configured yet; the Vite dev server proxies `/api` to `http://localhost:8000`.
- No GitHub token support; unauthenticated GitHub API is limited to 60 requests/hour.
