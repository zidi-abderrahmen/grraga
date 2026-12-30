import { modeLabel } from "../utils/comparisonFormatters.js";
import type { StreamProgressEvent } from "../types.js";
import { SpinnerIcon } from "./icons.js";

type Props = {
  progress: StreamProgressEvent | null;
};

export function ComparisonProgress({ progress }: Props) {
  const hasCount =
    progress !== null &&
    typeof progress.current === "number" &&
    typeof progress.total === "number" &&
    progress.total > 0;

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-4"
    >
      <p className="flex items-center gap-2.5 text-sm text-fg-2">
        <SpinnerIcon className="size-4 shrink-0 text-accent" />
        {progress ? (
          <span>
            {progress.mode && (
              <span className={progress.mode === "code-aware" ? "text-code" : "text-simple"}>
                {modeLabel(progress.mode)}:{" "}
              </span>
            )}
            {progress.message}
          </span>
        ) : (
          <span>Connecting to the server…</span>
        )}
      </p>
      {hasCount && (
        <div className="flex items-center gap-3">
          <progress
            value={progress.current}
            max={progress.total}
            className="h-1.5 w-full overflow-hidden rounded-full bg-raised [&::-moz-progress-bar]:bg-accent [&::-webkit-progress-bar]:bg-raised [&::-webkit-progress-value]:rounded-full [&::-webkit-progress-value]:bg-accent"
          >
            {progress.current} of {progress.total}
          </progress>
          <span className="shrink-0 font-mono text-xs text-muted">
            {progress.current}/{progress.total}
          </span>
        </div>
      )}
    </div>
  );
}
