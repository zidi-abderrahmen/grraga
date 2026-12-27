# STATE.md

Done: step 1 - repo link and file list: backend API (`POST /api/repo/files`) with URL, repo size (20 MB) and file count (500) limits, plus a minimal React page showing the input, button, file list and error messages. Tests pass (11).

Next: step 2 - fetch file contents with limits and code-aware chunking (Python first).

Known problems:
- Node/npm is not installed in this environment, so the React page has not been run or built yet; run `npm install` and `npm run dev` in `frontend/`.
- Production frontend API URL/CORS is not configured yet; the Vite dev server proxies `/api` to `http://localhost:8000`.
- No GitHub token support; unauthenticated GitHub API is limited to 60 requests/hour.
