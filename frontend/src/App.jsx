import { useEffect, useState } from "react";

const API_BASE_URL = __API_BASE_URL__.replace(/\/+$/, "");

const DEMOS = [
  {
    label: "tawsil-food",
    repoUrl: "https://github.com/zidi-abderrahmen/tawsil-food",
  },
  {
    label: "markupsafe",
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
    return "Limit reached (429). Saved demos are free; please try again later.";
  }
  if (status === 413) {
    return "Repository is too large to index. Try a smaller public repository.";
  }
  if (status === 404) {
    return "Repository not found or private. Only public repositories are supported.";
  }
  if (status === 400) {
    return "Check the GitHub repo link and question, then try again.";
  }
  if (status >= 500) {
    return "The model providers failed. Please try again later.";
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
    <section className="comparison panel" aria-label="Comparison result">
      {comparison.saved && (
        <p className="saved-badge" role="status">
          Saved result · date {comparison.saved_at} · model {comparison.model}.
          Free: loaded without calling a model.
        </p>
      )}

      {comparison.warning && (
        <p className="compare-warning" role="alert">
          {comparison.warning}
        </p>
      )}

      <div className="result-heading">
        {primary && (
          <h2>
            {primary.owner}/{primary.repo} ({primary.file_count} files,{" "}
            {primary.chunk_count} chunks, branch: {primary.default_branch})
          </h2>
        )}
        {primary && (
          <p className="hint">
            {formatIndexing(primary.indexing, primary.commit)}
          </p>
        )}
        <p className="compare-question">
          <strong>Question:</strong> {comparison.question}
        </p>
      </div>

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
      setError("Enter a public GitHub repo link, like https://github.com/owner/repo.");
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
      <header className="hero">
        <p className="eyebrow">GitHub Repository RAG Assistant</p>
        <h1>Ask a public repo a question. Compare chunking modes with cited sources.</h1>
        <p className="lede">
          Compare <strong>Simple</strong> line chunks and <strong>Code-aware</strong>{" "}
          function/class chunks side by side. Every answer cites the retrieved
          file and line numbers.
        </p>
      </header>

      {savedDemos.length > 0 && (
        <section className="panel demo-panel" aria-labelledby="saved-demos-heading">
          <div className="section-heading">
            <div>
              <h2 id="saved-demos-heading">
                Saved markupsafe comparisons <span className="pill">Free</span>
              </h2>
              <p className="hint">
                One click loads saved Simple vs Code-aware answers. No model
                call, no daily limit, works even if providers are rate-limited.
              </p>
            </div>
          </div>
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

      <section className="panel live-panel" aria-labelledby="live-heading">
        <div className="section-heading">
          <div>
            <h2 id="live-heading">
              Compare Simple vs Code-aware live <span className="pill">2 calls</span>
            </h2>
            <p className="hint">
              Limit: 5 live model calls per visitor per day. A live compare asks
              both modes, so it uses 2 calls. Saved demos are always free.
            </p>
          </div>
        </div>

        <form className="compare-form" onSubmit={handleSubmit}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="repo-url">Public GitHub repo link</label>
              <input
                id="repo-url"
                type="text"
                inputMode="url"
                autoComplete="url"
                maxLength={300}
                placeholder="https://github.com/owner/repo"
                value={repoUrl}
                onChange={(event) => setRepoUrl(event.target.value)}
              />
            </div>

            <div className="field">
              <label htmlFor="question">Question</label>
              <input
                id="question"
                type="text"
                maxLength={500}
                placeholder="Where are retries handled?"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
              />
            </div>
          </div>

          <div className="demo-picker">
            <span className="picker-label">Quick-fill a demo repo link:</span>
            <div className="demo-buttons">
              {DEMOS.map((demo) => (
                <button
                  type="button"
                  key={demo.repoUrl}
                  onClick={() => setRepoUrl(demo.repoUrl)}
                  disabled={loading}
                >
                  Use demo: {demo.label}
                </button>
              ))}
            </div>
          </div>

          <div className="form-actions">
            <button type="submit" className="primary" disabled={loading}>
              {loading ? "Comparing Simple and Code-aware..." : "Compare answers"}
            </button>
            <span className="hint">
              Groq answers first; OpenRouter is only used if Groq returns 429 or
              fails. Answers show the model and provider used.
            </span>
          </div>
        </form>
      </section>

      {loading && progress && (
        <div className="loading-panel panel" role="status" aria-live="polite">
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

      {error && (
        <p className="error-banner" role="alert">
          {error}
        </p>
      )}

      {result && <CompareResult comparison={result} />}

      <section className="panel how-it-works" aria-labelledby="how-heading">
        <h2 id="how-heading">How it works</h2>
        <ul>
          <li>
            <strong>Retrieval:</strong> files are split into chunks and embedded
            with bge-small; your question retrieves the top 5 chunks. Simple
            splits by lines. Code-aware uses Python Tree-sitter to keep
            functions and classes together; other languages currently fall back
            to line splitting.
          </li>
          <li>
            <strong>Answers:</strong> Groq is tried first; OpenRouter is only
            used when Groq returns 429 or fails. Both providers failing shows a
            clear error. Compare mode warns when the two sides used different
            models, because that is not a fair comparison.
          </li>
          <li>
            <strong>Limits and demos:</strong> each visitor gets 5 live model
            calls per UTC day (a compare uses 2). Saved markupsafe demos are
            free. Bad, private, or too-large repo links are rejected with a
            clear message without spending model calls.
          </li>
          <li>
            <strong>Eval result (honest):</strong> on 10 pre-written markupsafe
            retrieval questions, both Simple and Code-aware found the expected
            chunk in the top 5 for 7/10 (MRR 0.3617 Simple, 0.3917 Code-aware).
            Both missed <code>Markup.format</code>, <code>Markup.__add__</code>{" "}
            and <code>Markup.__mod__</code> in the top 5. An embed-header
            experiment lowered top-5 hits to 6/10 and was reverted. This is a
            small retrieval-only check, not a broad quality claim.
          </li>
        </ul>
      </section>
    </main>
  );
}
