import { ComparisonColumn } from "./ComparisonColumn.jsx";
import { formatIndexing, modeLabel, providerLabel, primaryResult } from "../utils/comparisonFormatters.js";

export function ComparisonResult({ comparison }) {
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
        <ComparisonColumn title="Simple" side={comparison.simple} />
        <ComparisonColumn title="Code-aware" side={comparison.code_aware} />
      </div>
    </section>
  );
}
