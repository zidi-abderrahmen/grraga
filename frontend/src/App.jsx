import { useEffect, useState } from "react";

const API_BASE_URL = __API_BASE_URL__.replace(/\/+$/, "");

const DEMOS = [
  {
    label: "Demo: tawsil-food",
    repoUrl: "https://github.com/zidi-abderrahmen/tawsil-food",
  },
  {
    label: "Demo: markupsafe",
    repoUrl: "https://github.com/pallets/markupsafe",
  },
];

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

function modeLabel(mode) {
  return mode === "code-aware" ? "Code-aware" : "Simple";
}

function providerLabel(provider) {
  if (provider === "groq") return "Groq";
  if (provider === "openrouter") return "OpenRouter";
  return provider;
}

function sideResult(side) {
  return side?.ok && side.result ? side.result : null;
}

function primaryResult(comparison) {
  return sideResult(comparison?.simple) || sideResult(comparison?.code_aware);
}

function CompareColumn({ title, side }) {
  const result = sideResult(side);
  return (
    <section className="compare-column" aria-label={`${title} result`}>
      <h2>{title}</h2>
      {!side?.ok || !result ? (
        <p role="alert" className="side-error">
          {errorMessage(side?.error, side?.status)}
        </p>
      ) : (
        <>
          <p className="side-meta">
            Mode: {modeLabel(side.mode)}
            {result.model ? ` · Model: ${result.model}` : ""}
            {result.provider
              ? ` · Provider: ${providerLabel(result.provider)}`
              : ""}
          </p>

          {result.warnings?.length > 0 && (
            <section role="alert" aria-label={`${title} warnings`}>
              <h3>Warnings</h3>
              <ul>
                {result.warnings.map((warning, index) => (
                  <li key={index}>{warning}</li>
                ))}
              </ul>
            </section>
          )}

          <section>
            <h3>Answer</h3>
            <pre>{result.answer}</pre>
            {result.usage && (
              <p className="tokens">
                Tokens: prompt {result.usage.prompt_tokens}, completion{" "}
                {result.usage.completion_tokens}, total{" "}
                {result.usage.total_tokens}
                {result.finish_reason ? ` (finish: ${result.finish_reason})` : ""}
                {typeof result.request_tokens_estimate === "number"
                  ? ` · request estimate ${result.request_tokens_estimate}`
                  : ""}
              </p>
            )}
          </section>

          <section>
            <h3>Retrieved chunks ({result.chunks.length})</h3>
            {result.chunks.length === 0 ? (
              <p>No chunks were sent to the model.</p>
            ) : (
              <ol>
                {result.chunks.map((chunk) => (
                  <li key={`${chunk.label}-${chunk.path}-${chunk.start_line}`}>
                    <h4>
                      [{chunk.label}] {chunk.path}:{chunk.start_line}-
                      {chunk.end_line}
                      {chunk.symbol ? ` — ${chunk.symbol}` : " — (no symbol)"}{" "}
                      (score {chunk.score.toFixed(3)}
                      {chunk.truncated ? ", truncated" : ""})
                    </h4>
                    <pre>{chunk.text}</pre>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </>
      )}
    </section>
  );
}

function CompareResult({ comparison }) {
  const primary = primaryResult(comparison);
  return (
    <section className="comparison">
      {comparison.saved && (
        <p className="saved-badge" role="status">
          Saved result · date {comparison.saved_at} · model {comparison.model}.
          Loaded without calling Groq.
        </p>
      )}

      {comparison.warning && (
        <p className="compare-warning" role="alert">
          {comparison.warning}
        </p>
      )}

      {primary && (
        <h2>
          {primary.owner}/{primary.repo} ({primary.file_count} files,{" "}
          {primary.chunk_count} chunks, branch: {primary.default_branch})
        </h2>
      )}
      {primary && <p>{formatIndexing(primary.indexing, primary.commit)}</p>}
      <p className="compare-question">
        <strong>Question:</strong> {comparison.question}
      </p>

      <div className="compare-grid">
        <CompareColumn title="Simple" side={comparison.simple} />
        <CompareColumn title="Code-aware" side={comparison.code_aware} />
      </div>
    </section>
  );
}

export default function App() {
  const [repoUrl, setRepoUrl] = useState("");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(null);
  const [savedDemos, setSavedDemos] = useState([]);

  useEffect(() => {
    let cancelled = false;
    async function loadSavedDemos() {
      try {
        const response = await fetch(`${API_BASE_URL}/api/repo/compare/demos`);
        if (!response.ok) return;
        const data = await response.json();
        if (!cancelled && Array.isArray(data?.demos)) {
          setSavedDemos(data.demos);
        }
      } catch {
        // Saved demos are optional; live comparisons still work.
      }
    }
    loadSavedDemos();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setResult(null);
    setProgress(null);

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
      const response = await fetch(`${API_BASE_URL}/api/repo/compare/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo_url: repoUrl, question, top_k: 5 }),
      });

      if (!response.ok) {
        let data = null;
        try {
          data = await response.json();
        } catch {
          data = null;
        }
        setError(errorMessage(data?.detail, response.status));
        return;
      }

      if (!response.body) {
        throw new Error("Streaming response is not supported.");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      const handleLine = (line) => {
        const trimmed = line.trim();
        if (!trimmed) return;
        const streamEvent = JSON.parse(trimmed);
        if (streamEvent.type === "progress") {
          setProgress(streamEvent);
        } else if (streamEvent.type === "result") {
          setResult(streamEvent.data);
        } else if (streamEvent.type === "error") {
          setError(errorMessage(streamEvent.detail, streamEvent.status));
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let newlineIndex = buffer.indexOf("\n");
        while (newlineIndex !== -1) {
          handleLine(buffer.slice(0, newlineIndex));
          buffer = buffer.slice(newlineIndex + 1);
          newlineIndex = buffer.indexOf("\n");
        }
      }
      buffer += decoder.decode();
      if (buffer.trim()) handleLine(buffer);
    } catch {
      setError("Could not reach the server. Please check your network connection and try again.");
    } finally {
      setLoading(false);
      setProgress(null);
    }
  }

  function loadSavedDemo(demo) {
    setError("");
    setProgress(null);
    setResult(demo);
    setRepoUrl(demo.repo_url || "https://github.com/pallets/markupsafe");
    setQuestion(demo.question);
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

        <div className="demo-buttons">
          {DEMOS.map((demo) => (
            <button
              type="button"
              key={demo.repoUrl}
              onClick={() => setRepoUrl(demo.repoUrl)}
              disabled={loading}
            >
              {demo.label}
            </button>
          ))}
        </div>

        <button type="submit" disabled={loading}>
          {loading ? "Comparing Simple and Code-aware..." : "Compare answers"}
        </button>
      </form>

      {savedDemos.length > 0 && (
        <section className="saved-demos">
          <h2>Saved markupsafe comparisons</h2>
          <p className="hint">
            Loads saved results without calling Groq. Simple and Code-aware
            answers are shown side by side.
          </p>
          <div className="saved-buttons">
            {savedDemos.map((demo) => (
              <button
                type="button"
                key={demo.id || demo.question}
                onClick={() => loadSavedDemo(demo)}
                disabled={loading}
              >
                <span>{demo.question}</span>
                <small>
                  Saved {demo.saved_at} · {demo.model}
                </small>
              </button>
            ))}
          </div>
        </section>
      )}

      {loading && progress && (
        <div role="status" aria-live="polite">
          <p>
            {progress.mode ? `${modeLabel(progress.mode)}: ` : ""}
            {progress.message}
          </p>
          {typeof progress.current === "number" &&
            typeof progress.total === "number" &&
            progress.total > 0 && (
              <progress value={progress.current} max={progress.total} />
            )}
        </div>
      )}

      {error && <p role="alert">{error}</p>}

      {result && <CompareResult comparison={result} />}
    </main>
  );
}
