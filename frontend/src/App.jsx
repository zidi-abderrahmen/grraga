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

    setLoading(true);
    try {
      const response = await fetch("/api/repo/files", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo_url: repoUrl }),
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
        <label htmlFor="repo-url">Public GitHub repo link</label>
        <input
          id="repo-url"
          type="text"
          inputMode="url"
          placeholder="https://github.com/owner/repo"
          value={repoUrl}
          onChange={(event) => setRepoUrl(event.target.value)}
        />
        <button type="submit" disabled={loading}>
          {loading ? "Loading files..." : "List files"}
        </button>
      </form>

      {error && <p role="alert">{error}</p>}

      {result && (
        <section>
          <h2>
            {result.owner}/{result.repo} ({result.file_count} files, branch:{" "}
            {result.default_branch})
          </h2>
          {result.files.length === 0 ? (
            <p>No files found in this repository.</p>
          ) : (
            <ul>
              {result.files.map((file) => (
                <li key={file.path}>{file.path}</li>
              ))}
            </ul>
          )}
        </section>
      )}
    </main>
  );
}
