import { providerLabel } from "../utils/comparisonFormatters.js";
import { errorMessage } from "../utils/errorMessage.js";
import type { Strategy } from "../strategies.js";
import type { ComparisonSide } from "../types.js";
import { AlertIcon } from "./icons.js";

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
            <div role="alert" className="flex flex-col gap-1 rounded-lg bg-warning/10 p-3 text-sm text-warning">
              <p className="font-medium">Warnings</p>
              <ul className="flex list-disc flex-col gap-1 pl-5">
                {result.warnings.map((warning, index) => (
                  <li key={index}>{warning}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="whitespace-pre-wrap break-words text-[15px] leading-relaxed text-fg">
            {result.answer}
          </div>

          {result.usage && (
            <p className="border-t border-border pt-3 font-mono text-xs leading-relaxed text-muted">
              {result.usage.total_tokens} tokens ({result.usage.prompt_tokens} prompt,{" "}
              {result.usage.completion_tokens} completion)
              {result.finish_reason ? ` · finish ${result.finish_reason}` : ""}
              {typeof result.request_tokens_estimate === "number"
                ? ` · estimate ${result.request_tokens_estimate}`
                : ""}
            </p>
          )}
        </>
      )}
    </section>
  );
}
