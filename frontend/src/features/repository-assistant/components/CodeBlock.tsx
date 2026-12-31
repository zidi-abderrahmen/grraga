import { useEffect, useRef, useState, type ReactNode } from "react";
import { CheckIcon, CopyIcon } from "./icons.js";

type Props = {
  code: string;
  language?: string;
  header?: ReactNode;
  className?: string;
  preClassName?: string;
};

type CopyStatus = "idle" | "copied" | "error";

export function CodeBlock({
  code,
  language,
  header,
  className = "",
  preClassName = "",
}: Props) {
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
      await navigator.clipboard.writeText(code);
      setStatus("copied");
    } catch {
      setStatus("error");
    }
    timerRef.current = window.setTimeout(() => setStatus("idle"), 1800);
  }

  const copyLabel = status === "copied" ? "Copied" : status === "error" ? "Copy failed" : "Copy";

  return (
    <div
      className={`min-w-0 overflow-hidden rounded-xl border border-border bg-surface ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 border-b border-border bg-surface px-3 py-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 font-mono text-xs text-fg-2">
          {header}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {language && (
            <span className="font-mono text-[11px] uppercase tracking-wide text-muted">
              {language}
            </span>
          )}
          <button
            type="button"
            onClick={handleCopy}
            aria-label={
              status === "copied" ? "Copied code" : status === "error" ? "Copy failed" : "Copy code"
            }
            className={`inline-flex h-7 items-center gap-1.5 rounded-md border border-border px-2 text-xs transition-colors hover:bg-raised hover:text-fg ${
              status === "error" ? "text-error" : "text-fg-2"
            }`}
          >
            {status === "copied" ? (
              <CheckIcon className="size-3.5 text-success" />
            ) : (
              <CopyIcon className="size-3.5" />
            )}
            <span aria-live="polite">{copyLabel}</span>
          </button>
        </div>
      </div>
      <pre
        className={`overflow-x-auto bg-background p-3 font-mono text-xs leading-relaxed text-fg-2 ${preClassName}`}
      >
        <code className="whitespace-pre">{code}</code>
      </pre>
    </div>
  );
}
