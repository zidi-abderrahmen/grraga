import { modeLabel } from "../utils/comparisonFormatters.js";
import type { StreamProgressEvent } from "../types.js";

type Props = {
  progress: StreamProgressEvent | null;
};

export function ComparisonProgress({ progress }: Props) {
  if (!progress) return null;

  return (
    <div className="bg-white border border-[#54aeff] rounded-[12px] p-[1.15rem] mb-4 shadow-[0_1px_2px_rgba(31,35,40,0.04)] resp-panel" role="status" aria-live="polite">
      <p className="font-semibold">
        {progress.mode ? `${modeLabel(progress.mode)}: ` : ""}
        {progress.message}
      </p>
      {typeof progress.current === "number" &&
        typeof progress.total === "number" &&
        progress.total > 0 && (
          <progress value={progress.current} max={progress.total} className="w-full" />
        )}
    </div>
  );
}
