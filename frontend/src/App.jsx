import { useState } from "react";

function errorMessage(detail, status) {
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => item?.msg)
      .filter((msg) => typeof msg === "string" && msg);
    if (messages.length > 0) return messages.join(" ");
  }
  return `Request failed (HTTP ${status}).`;
}

export default function App() {
  const [repoUrl, setRepoUrl] = useState("");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setResult(null);

    if (!repoUrl.trim()) {
      setError("Enter a public GitHub repo link.");
      return;
    }
    if (!question.trim()) {
      setError("Enter a question about the repository.");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch("/api/repo/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo_url: repoUrl, question, top_k: 5 }),
      });

      let data = null;
      try {
        data = await response.json();
      } catch {
        data = null;
      }

      if (!response.ok) {
        setError(errorMessage(data?.detail, response.status));
        return;
      }

      setResult(data);
    } catch {
      setError("Could not reach the server. Make sure the backend is running.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main>
      <h1>GitHub Repository RAG Assistant</h1>

      <form onSubmit={handleSubmit}>
        <div>
          <label htmlFor="repo-url">Public GitHub repo link</label>
          <input
            id="repo-url"
            type="text"
            inputMode="url"
            placeholder="https://github.com/owner/repo"
            value={repoUrl}
            onChange={(event) => setRepoUrl(event.target.value)}
          />
        </div>

        <div>
          <label htmlFor="question">Question</label>
          <input
            id="question"
            type="text"
            placeholder="Where are retries handled?"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
          />
        </div>

        <button type="submit" disabled={loading}>
          {loading ? "Searching chunks..." : "Search chunks"}
        </button>
      </form>

      {error && <p role="alert">{error}</p>}

      {result && (
        <section>
          <h2>
            {result.owner}/{result.repo} ({result.file_count} files,{" "}
            {result.chunk_count} chunks, branch: {result.default_branch})
          </h2>

          {result.warnings?.length > 0 && (
            <section role="alert" aria-label="Index warnings">
              <h3>Warnings</h3>
              <ul>
                {result.warnings.map((warning, index) => (
                  <li key={index}>{warning}</li>
                ))}
              </ul>
            </section>
          )}

          {result.results.length === 0 ? (
            <p>No matching chunks found.</p>
          ) : (
            <ol>
              {result.results.map((chunk, index) => (
                <li key={`${chunk.path}-${chunk.start_line}-${index}`}>
                  <h3>
                    {chunk.path}:{chunk.start_line}-{chunk.end_line} (score{" "}
                    {chunk.score.toFixed(3)})
                  </h3>
                  <pre>{chunk.text}</pre>
                </li>
              ))}
            </ol>
          )}
        </section>
      )}
    </main>
  );
}
