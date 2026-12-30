import { DEMOS } from "../demoRepositories.js";

export function RepositoryQuestionForm({ repoUrl, question, onRepoChange, onQuestionChange, onSubmit, loading }) {
  return (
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

      <form className="compare-form" onSubmit={onSubmit}>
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
              onChange={(event) => onRepoChange(event.target.value)}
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
              onChange={(event) => onQuestionChange(event.target.value)}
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
                onClick={() => onRepoChange(demo.repoUrl)}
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
  );
}
