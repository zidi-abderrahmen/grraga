import { useRef } from "react";
import type { QuotaInfo } from "../types.js";
import { RepoPicker } from "./RepoPicker.js";
import { AlertIcon, ArrowUpIcon, SpinnerIcon } from "./icons.js";

type Props = {
  repoUrl: string;
  question: string;
  onRepoChange: (value: string) => void;
  onQuestionChange: (value: string) => void;
  onSubmit: (event: React.FormEvent<HTMLFormElement>) => void;
  loading: boolean;
  validationError: string;
  variant: "hero" | "docked";
  activeModel?: string;
  quota?: QuotaInfo | null;
};

const QUESTION_MAX = 500;

export function Composer({
  repoUrl,
  question,
  onRepoChange,
  onQuestionChange,
  onSubmit,
  loading,
  validationError,
  variant,
  activeModel,
  quota,
}: Props) {
  const formRef = useRef<HTMLFormElement>(null);
  const remaining = QUESTION_MAX - question.length;

  return (
    <div className="flex flex-col gap-2">
      <form
        ref={formRef}
        onSubmit={onSubmit}
        aria-label="Ask a question"
        className="flex flex-col gap-2 rounded-2xl border border-border-input bg-elevated p-3 transition-colors focus-within:border-accent"
      >
        <RepoPicker
          repoUrl={repoUrl}
          onRepoChange={onRepoChange}
          disabled={loading}
          placement={variant === "docked" ? "up" : "down"}
        />

        <label htmlFor="question" className="sr-only">
          Question
        </label>
        <textarea
          id="question"
          rows={variant === "hero" ? 3 : 1}
          maxLength={QUESTION_MAX}
          placeholder="Ask about the code — e.g. Where are retries handled?"
          value={question}
          onChange={(event) => onQuestionChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter" || event.shiftKey) return;
            if (event.nativeEvent.isComposing || event.keyCode === 229) return;
            event.preventDefault();
            if (!loading) formRef.current?.requestSubmit();
          }}
          aria-describedby="composer-hint"
          aria-invalid={validationError ? true : undefined}
          className="field-sizing-content max-h-48 min-h-11 w-full resize-none bg-transparent px-1 py-2 text-[15px] leading-relaxed text-fg placeholder:text-muted focus-visible:outline-none"
        />

        <div className="flex items-center justify-between gap-3">
          <div className="flex min-w-0 flex-col gap-0.5">
            <p id="composer-hint" className="min-w-0 text-xs leading-relaxed text-muted">
              {quota ? (
                <>
                  Today&apos;s calls: {quota.used} / {quota.limit}
                  <span className="text-fg-2"> · {quota.remaining} remaining</span>
                </>
              ) : (
                "Live compare uses 2 of 5 daily calls"
              )}
              <span className="hidden md:inline"> · 2 per comparison · Groq first, OpenRouter fallback</span>
              {remaining <= 50 && (
                <span className="text-warning"> · {remaining} characters left</span>
              )}
            </p>
            {activeModel && (
              <p
                className="flex min-w-0 items-center gap-1 font-mono text-[11px] text-muted"
                title="Active model from the latest answer"
              >
                <span className="shrink-0">Model:</span>
                <span className="truncate text-fg-2">{activeModel}</span>
              </p>
            )}
          </div>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex h-10 shrink-0 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-background transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-70"
          >
            {loading ? <SpinnerIcon /> : <ArrowUpIcon />}
            {loading ? "Comparing…" : "Compare"}
          </button>
        </div>
      </form>

      {validationError && (
        <p role="alert" className="flex items-start gap-2 px-1 text-sm text-error">
          <AlertIcon className="mt-0.5 size-4 shrink-0" />
          {validationError}
        </p>
      )}
    </div>
  );
}
