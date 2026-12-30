import type { SavedDemo } from "../types.js";
import { repoDisplayName } from "../utils/repoDisplayName.js";

type Props = {
  savedDemos: SavedDemo[];
  onSelectDemo: (demo: SavedDemo) => void;
  loading: boolean;
};

export function SavedDemoSuggestions({ savedDemos, onSelectDemo, loading }: Props) {
  if (savedDemos.length === 0) return null;

  return (
    <section aria-labelledby="saved-demos-heading" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="saved-demos-heading" className="text-sm font-medium text-fg-2">
          Saved comparisons
        </h2>
        <p className="text-xs text-success">Free · loads instantly, no model call</p>
      </div>
      <ul className="grid gap-2 sm:grid-cols-2">
        {savedDemos.map((demo) => (
          <li key={demo.id || demo.question}>
            <button
              type="button"
              onClick={() => onSelectDemo(demo)}
              disabled={loading}
              className="flex h-full w-full flex-col items-start gap-1.5 rounded-xl border border-border bg-surface p-4 text-left transition-colors hover:border-border-input hover:bg-elevated active:bg-raised disabled:cursor-not-allowed disabled:opacity-60"
            >
              <span className="text-pretty text-sm leading-relaxed text-fg">{demo.question}</span>
              <span className="font-mono text-xs text-muted">
                {repoDisplayName(demo.repo_url || "https://github.com/pallets/markupsafe")}
                {demo.saved_at ? ` · ${demo.saved_at}` : ""}
                {demo.model ? ` · ${demo.model}` : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
