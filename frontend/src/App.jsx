import { useState } from "react";

const API_BASE_URL = __API_BASE_URL__.replace(/\/+$/, "");

function errorMessage(detail, status) {
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => item?.msg)
      .filter((msg) => typeof msg === "string" && msg);
    if (messages.length > 0) return messages.join(" ");
  }
  if (status === 429) {
    return "Groq rate limit reached (429). Please wait a moment and try again.";
  }
  return `Request failed (HTTP ${status}).`;
}

function formatIndexing(indexing, commit) {
  if (!indexing) return "";
  const timings = indexing.timings || {};
  const seconds = (value) => Number(value || 0).toFixed(2);
  const phases = [
    `download ${seconds(timings.download_seconds)}s`,
    `chunking ${seconds(timings.chunking_seconds)}s`,
    `embedding ${seconds(timings.embedding_seconds)}s`,
  ].join(", ");
  const shortCommit = commit ? `, commit ${commit.slice(0, 8)}` : "";

  if (indexing.source === "built") {
    return `Indexed in ${seconds(timings.total_seconds)}s (${phases}${shortCommit}).`;
  }
  const source =
    indexing.source === "prebuilt"
      ? "pre-built demo index"
      : indexing.source === "disk"
        ? "saved disk index"
        : "in-memory index";
  return `Loaded ${source} in ${seconds(indexing.load_seconds)}s; original indexing took ${seconds(
    timings.total_seconds
  )}s (${phases}${shortCommit}).`;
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
      const response = await fetch(`${API_BASE_URL}/api/repo/answer`, {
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
      setError("Could not reach the server. Please check your network connection and try again.");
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
          {loading ? "Indexing and answering..." : "Ask"}
        </button>
      </form>

      {error && <p role="alert">{error}</p>}

      {result && (
        <section>
          <h2>
            {result.owner}/{result.repo} ({result.file_count} files,{" "}
            {result.chunk_count} chunks, branch: {result.default_branch})
          </h2>

          <p>{formatIndexing(result.indexing, result.commit)}</p>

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

          <section>
            <h2>Answer</h2>
            <pre>{result.answer}</pre>
            {result.usage && (
              <p>
                Tokens: prompt {result.usage.prompt_tokens}, completion{" "}
                {result.usage.completion_tokens}, total{" "}
                {result.usage.total_tokens}
                {result.finish_reason ? ` (finish: ${result.finish_reason})` : ""}
              </p>
            )}
          </section>

          <section>
            <h2>Chunks used</h2>
            {result.chunks.length === 0 ? (
              <p>No chunks were sent to the model.</p>
            ) : (
              <ol>
                {result.chunks.map((chunk) => (
                  <li key={`${chunk.label}-${chunk.path}-${chunk.start_line}`}>
                    <h3>
                      [{chunk.label}] {chunk.path}:{chunk.start_line}-
                      {chunk.end_line} (score {chunk.score.toFixed(3)}
                      {chunk.truncated ? ", truncated" : ""})
                    </h3>
                    <pre>{chunk.text}</pre>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </section>
      )}
    </main>
  );
}
