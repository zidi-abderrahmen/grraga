export function SavedDemosSection({ savedDemos, onSelectDemo, loading }) {
  if (!savedDemos || savedDemos.length === 0) return null;

  return (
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
            onClick={() => onSelectDemo(demo)}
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
  );
}
