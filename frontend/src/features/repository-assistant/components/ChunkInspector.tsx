import { useId, useState } from "react";
import { STRATEGIES, strategySide, type Strategy } from "../strategies.js";
import { sideResult } from "../utils/comparisonFormatters.js";
import type { Comparison, ComparisonSide } from "../types.js";
import { ChevronDownIcon } from "./icons.js";

type Props = {
  comparison: Comparison;
};

export function ChunkInspector({ comparison }: Props) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  return (
    <section className="rounded-xl border border-border">
      <h3>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen((value) => !value)}
          className="flex min-h-14 w-full items-center justify-between gap-4 rounded-xl px-4 py-3 text-left transition-colors hover:bg-surface"
        >
          <span className="flex flex-col">
            <span className="text-sm font-medium text-fg-2">Inspect retrieved chunks</span>
            <span className="text-xs leading-relaxed text-muted">
              See the exact code each strategy sent to the model
            </span>
          </span>
          <ChevronDownIcon
            className={`size-4 shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`}
          />
        </button>
      </h3>

      {open && (
        <div id={panelId} className="grid gap-6 border-t border-border p-4 lg:grid-cols-2">
          {STRATEGIES.map((strategy) => (
            <ChunkList
              key={strategy.key}
              strategy={strategy}
              side={strategySide(comparison, strategy.key)}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function ChunkList({ strategy, side }: { strategy: Strategy; side: ComparisonSide }) {
  const result = sideResult(side);

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <h4 className="flex items-center gap-2 text-sm font-semibold">
        <span aria-hidden="true" className={`size-2 rounded-full ${strategy.dotClass}`} />
        <span className={strategy.textClass}>{strategy.title}</span>
        {result && (
          <span className="text-xs font-normal text-muted">{result.chunks.length} chunks</span>
        )}
      </h4>

      {!result ? (
        <p className="text-sm text-muted">No chunks: this side failed.</p>
      ) : result.chunks.length === 0 ? (
        <p className="text-sm text-muted">No chunks were sent to the model.</p>
      ) : (
        <ol className="flex flex-col gap-2">
          {result.chunks.map((chunk) => (
            <li key={`${chunk.label}-${chunk.path}-${chunk.start_line}`}>
              <details className="group rounded-lg border border-border bg-surface">
                <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-2 gap-y-1 px-3 py-2.5 font-mono text-xs text-fg-2 hover:text-fg">
                  <ChevronDownIcon className="size-3.5 shrink-0 -rotate-90 text-muted transition-transform group-open:rotate-0" />
                  <span className="text-muted">[{chunk.label}]</span>
                  <span className="min-w-0 break-all text-fg">
                    {chunk.path}:{chunk.start_line}–{chunk.end_line}
                  </span>
                  <span>{chunk.symbol ?? "(no symbol)"}</span>
                  <span className="text-muted">score {chunk.score.toFixed(3)}</span>
                  {chunk.truncated && (
                    <span className="rounded border border-warning/40 px-1 text-warning">truncated</span>
                  )}
                </summary>
                <pre className="max-h-96 overflow-auto border-t border-border bg-background p-3 font-mono text-xs leading-relaxed text-fg-2">
                  <code>{chunk.text}</code>
                </pre>
              </details>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
