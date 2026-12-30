import { modeLabel } from "../utils/comparisonFormatters.js";

export function ComparisonProgress({ progress }) {
  if (!progress) return null;

  return (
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
  );
}
