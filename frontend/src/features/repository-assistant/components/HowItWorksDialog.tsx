import type { RefObject } from "react";
import { STRATEGIES } from "../strategies.js";
import { CloseIcon } from "./icons.js";

type Props = {
  dialogRef: RefObject<HTMLDialogElement | null>;
  onClose: () => void;
  onClosed: () => void;
};

const STRATEGY_DETAILS: Record<string, string> = {
  simple: "Splits every file into fixed line ranges. Works for any language.",
  code_aware:
    "Uses Python Tree-sitter to keep functions and classes whole. Other languages currently fall back to line splitting.",
};

export function HowItWorksDialog({ dialogRef, onClose, onClosed }: Props) {
  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="how-title"
      onClose={onClosed}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      className="m-auto max-h-[85dvh] w-[min(40rem,calc(100%-2rem))] max-w-none rounded-2xl border border-border bg-elevated p-0 text-fg backdrop:bg-background/75 max-sm:mb-0 max-sm:w-full max-sm:rounded-b-none"
    >
      <div className="flex flex-col gap-6 p-5 sm:p-6">
        <header className="flex items-start justify-between gap-4">
          <div className="flex flex-col gap-1">
            <h2 id="how-title" className="text-lg font-semibold text-balance">
              How it works
            </h2>
            <p className="text-sm leading-relaxed text-fg-2 text-pretty">
              Ask one question about a public GitHub repository. It is answered twice, once per
              chunking strategy, so you can see how the way code is split changes what the model
              reads.
            </p>
          </div>
          <button
            type="button"
            autoFocus
            onClick={onClose}
            aria-label="Close"
            className="inline-flex size-10 shrink-0 items-center justify-center rounded-lg text-fg-2 transition-colors hover:bg-raised hover:text-fg"
          >
            <CloseIcon />
          </button>
        </header>

        <section aria-labelledby="how-use" className="flex flex-col gap-2">
          <h3 id="how-use" className="text-sm font-semibold">
            How to use it
          </h3>
          <ol className="flex list-decimal flex-col gap-1 pl-5 text-sm leading-relaxed text-fg-2 marker:text-muted">
            <li>Pick a demo repository or paste a public GitHub link.</li>
            <li>Ask a question about the code and press Compare.</li>
            <li>Read both answers, then open the cited source lines on GitHub.</li>
          </ol>
        </section>

        <section aria-labelledby="how-strategies" className="flex flex-col gap-3">
          <h3 id="how-strategies" className="text-sm font-semibold">
            The two strategies
          </h3>
          <div className="grid gap-3 sm:grid-cols-2">
            {STRATEGIES.map((strategy) => (
              <div key={strategy.key} className="flex flex-col gap-1.5 rounded-xl border border-border bg-surface p-4">
                <p className={`flex items-center gap-2 text-sm font-semibold ${strategy.textClass}`}>
                  <span aria-hidden="true" className={`size-2 rounded-full ${strategy.dotClass}`} />
                  {strategy.title}
                </p>
                <p className="text-sm leading-relaxed text-fg-2">{STRATEGY_DETAILS[strategy.key]}</p>
              </div>
            ))}
          </div>
          <p className="text-sm leading-relaxed text-fg-2">
            Files are embedded with bge-small, and each strategy retrieves its top 5 chunks. Groq
            answers first; OpenRouter is used only when Groq returns 429 or fails. You are warned
            when the two sides used different models, because that is not a fair comparison.
          </p>
        </section>

        <section aria-labelledby="how-limits" className="flex flex-col gap-2">
          <h3 id="how-limits" className="text-sm font-semibold">
            Limits
          </h3>
          <ul className="flex list-disc flex-col gap-1 pl-5 text-sm leading-relaxed text-fg-2 marker:text-muted">
            <li>5 live model calls per visitor per UTC day. A compare uses 2.</li>
            <li>Saved comparisons are free and load without calling a model.</li>
            <li>Bad, private, or too-large repo links are rejected without spending calls.</li>
          </ul>
        </section>

        <section aria-labelledby="how-eval" className="flex flex-col gap-2 rounded-xl bg-surface p-4">
          <h3 id="how-eval" className="text-sm font-semibold">
            Honest eval result
          </h3>
          <p className="text-sm leading-relaxed text-fg-2">
            On 10 pre-written markupsafe retrieval questions, both strategies found the expected
            chunk in the top 5 for 7/10 (MRR 0.3617 Simple, 0.3917 Code-aware). Both missed{" "}
            <code className="font-mono text-xs text-fg">Markup.format</code>,{" "}
            <code className="font-mono text-xs text-fg">Markup.__add__</code> and{" "}
            <code className="font-mono text-xs text-fg">Markup.__mod__</code>. An embed-header
            experiment lowered top-5 hits to 6/10 and was reverted. This is a small retrieval-only
            check, not a broad quality claim.
          </p>
        </section>

        <div className="flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="inline-flex h-10 items-center rounded-xl bg-accent px-5 text-sm font-semibold text-background transition-colors hover:bg-accent-hover"
          >
            Got it
          </button>
        </div>
      </div>
    </dialog>
  );
}
