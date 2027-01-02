import { useId } from "react";
import type { Comparison, StreamProgressEvent } from "../types.js";
import { repoDisplayName } from "../utils/repoDisplayName.js";
import { ComparisonProgress } from "./ComparisonProgress.js";
import { ComparisonResult } from "./ComparisonResult.js";
import { MarkdownContent } from "./MarkdownContent.js";
import { AlertIcon } from "./icons.js";

type Props = {
  question: string;
  repoUrl: string;
  loading: boolean;
  progress: StreamProgressEvent | null;
  error: string;
  result: Comparison | null;
};

export function ComparisonTurn({ question, repoUrl, loading, progress, error, result }: Props) {
  const headingId = useId();

  return (
    <article aria-labelledby={headingId} className="flex flex-col gap-6">
      <h2 id={headingId} className="sr-only">
        Comparison for {repoDisplayName(repoUrl)}
      </h2>

      <div className="question-appear flex justify-end">
        <div className="flex max-w-[min(85%,40rem)] flex-col gap-1 rounded-2xl rounded-br-md bg-raised px-4 py-3">
          <p className="font-mono text-xs text-muted">{repoDisplayName(repoUrl)}</p>
          <MarkdownContent
            markdown={result?.question ?? question}
            className="text-[15px] leading-relaxed text-fg"
          />
        </div>
      </div>

      {loading && <ComparisonProgress progress={progress} />}

      {error && (
        <p
          role="alert"
          className="flex items-start gap-2.5 rounded-xl bg-error/10 p-4 text-sm leading-relaxed text-error"
        >
          <AlertIcon className="mt-0.5 size-4 shrink-0" />
          {error}
        </p>
      )}

      {result && <ComparisonResult comparison={result} />}
    </article>
  );
}
