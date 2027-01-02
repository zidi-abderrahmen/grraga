import { useEffect, useId, useRef, useState } from "react";
import { providerLabel } from "../utils/comparisonFormatters.js";
import { errorMessage } from "../utils/errorMessage.js";
import type { Strategy } from "../strategies.js";
import type { ComparisonSide } from "../types.js";
import { AlertIcon, CheckIcon, CopyIcon, InfoIcon } from "./icons.js";
import { CollapsibleWarning } from "./CollapsibleWarning.js";
import { FormattedAnswer } from "./FormattedAnswer.js";

type CopyStatus = "idle" | "copied" | "error";

function CopyMarkdownButton({ markdown }: { markdown: string }) {
  const [status, setStatus] = useState<CopyStatus>("idle");
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, []);

  async function handleCopy() {
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("Clipboard is unavailable.");
      }
      await navigator.clipboard.writeText(markdown);
      setStatus("copied");
    } catch {
      setStatus("error");
    }
    timerRef.current = window.setTimeout(() => setStatus("idle"), 1800);
  }

  const label =
    status === "copied" ? "Copied" : status === "error" ? "Copy failed" : "Copy";

  return (
    <button
      type="button"
      onClick={handleCopy}
      title={label}
      aria-label={
        status === "copied"
          ? "Copied answer Markdown"
          : status === "error"
            ? "Copy failed"
            : "Copy answer Markdown"
      }
      className={`inline-flex size-7 items-center justify-center rounded-md transition-colors hover:bg-raised hover:text-fg ${
        status === "error" ? "text-error" : "text-muted"
      }`}
    >
      {status === "copied" ? (
        <CheckIcon className="size-4 text-success" />
      ) : (
        <CopyIcon className="size-4" />
      )}
      <span className="sr-only" aria-live="polite">
        {label}
      </span>
    </button>
  );
}

function formatTokenCount(value: number): string {
  return value.toLocaleString("en-US");
}

type TokenUsageProps = {
  usage: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
  finishReason: string | null;
  requestEstimate: number | null;
};

function TokenUsage({ usage, finishReason, requestEstimate }: TokenUsageProps) {
  const tooltipId = useId();

  return (
    <div className="flex items-center gap-1 text-xs text-muted">
      <span className="tabular-nums">
        {formatTokenCount(usage.total_tokens)} tokens
      </span>
      <span className="group relative inline-flex">
        <button
          type="button"
          aria-label="Token usage details"
          aria-describedby={tooltipId}
          className="inline-flex size-6 items-center justify-center rounded-md text-muted transition-colors hover:bg-raised hover:text-fg-2 focus-visible:bg-raised"
        >
          <InfoIcon className="size-3.5" />
        </button>
        <span
          id={tooltipId}
          role="tooltip"
          className="pointer-events-none absolute bottom-full left-0 z-20 mb-1.5 hidden min-w-max flex-col gap-1 rounded-lg border border-border bg-elevated px-2.5 py-2 text-[11px] leading-relaxed text-fg-2 shadow-lg group-hover:flex group-focus-within:flex"
        >
          <span className="flex justify-between gap-4">
            <span className="text-muted">Input tokens</span>
            <span className="font-mono tabular-nums">
              {formatTokenCount(usage.prompt_tokens)}
            </span>
          </span>
          <span className="flex justify-between gap-4">
            <span className="text-muted">Output tokens</span>
            <span className="font-mono tabular-nums">
              {formatTokenCount(usage.completion_tokens)}
            </span>
          </span>
          {finishReason && (
            <span className="flex justify-between gap-4">
              <span className="text-muted">Finish reason</span>
              <span className="font-mono">{finishReason}</span>
            </span>
          )}
          {typeof requestEstimate === "number" && (
            <span className="flex justify-between gap-4">
              <span className="text-muted">Estimated request</span>
              <span className="font-mono tabular-nums">
                {formatTokenCount(requestEstimate)}
              </span>
            </span>
          )}
        </span>
      </span>
    </div>
  );
}

type Props = {
  strategy: Strategy;
  side: ComparisonSide;
  showHeading?: boolean;
};

export function AnswerPanel({ strategy, side, showHeading = true }: Props) {
  const result = side.ok && side.result ? side.result : null;

  return (
    <section
      aria-label={`${strategy.title} answer`}
      className="flex min-w-0 flex-col gap-4 rounded-xl border border-border bg-surface p-4 sm:p-5"
    >
      {showHeading && (
        <header className="flex items-center gap-2.5">
          <span aria-hidden="true" className={`size-2 rounded-full ${strategy.dotClass}`} />
          <h3 className={`text-sm font-semibold ${strategy.textClass}`}>{strategy.title}</h3>
          <span className="text-xs text-muted">{strategy.summary}</span>
        </header>
      )}

      {!result ? (
        <p role="alert" className="flex items-start gap-2 rounded-lg bg-error/10 p-3 text-sm text-error">
          <AlertIcon className="mt-0.5 size-4 shrink-0" />
          {errorMessage(side.ok ? undefined : side.error, side.ok ? undefined : side.status)}
        </p>
      ) : (
        <>
          {(result.model || result.provider) && (
            <dl className="flex flex-wrap gap-2 text-xs">
              {result.model && (
                <div className="flex gap-1 rounded-md bg-raised px-2 py-1">
                  <dt className="text-muted">Model</dt>
                  <dd className="break-all font-mono text-fg-2">{result.model}</dd>
                </div>
              )}
              {result.provider && (
                <div className="flex gap-1 rounded-md bg-raised px-2 py-1">
                  <dt className="text-muted">Provider</dt>
                  <dd className="text-fg-2">{providerLabel(result.provider)}</dd>
                </div>
              )}
            </dl>
          )}

          {result.warnings?.length > 0 && (
            <CollapsibleWarning label={`Warnings (${result.warnings.length})`}>
              <ul className="flex list-disc flex-col gap-1 pl-5">
                {result.warnings.map((warning, index) => (
                  <li key={index}>{warning}</li>
                ))}
              </ul>
            </CollapsibleWarning>
          )}

          <FormattedAnswer answer={result.answer} />

          <footer className="flex items-center gap-1 text-muted">
            <CopyMarkdownButton markdown={result.answer} />
            {result.usage && (
              <TokenUsage
                usage={result.usage}
                finishReason={result.finish_reason}
                requestEstimate={result.request_tokens_estimate}
              />
            )}
          </footer>
        </>
      )}
    </section>
  );
}
