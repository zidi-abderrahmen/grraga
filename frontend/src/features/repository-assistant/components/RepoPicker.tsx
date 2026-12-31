import { useEffect, useId, useRef, useState } from "react";
import { DEMOS } from "../demoRepositories.js";
import { repoDisplayName } from "../utils/repoDisplayName.js";
import { CheckIcon, ChevronDownIcon, RepoIcon } from "./icons.js";

type Props = {
  repoUrl: string;
  onRepoChange: (value: string) => void;
  disabled: boolean;
  placement?: "up" | "down";
};

export function RepoPicker({ repoUrl, onRepoChange, disabled, placement = "down" }: Props) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const inputId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);

  const activeDemo = DEMOS.find((demo) => demo.repoUrl === repoUrl);
  const name = repoDisplayName(repoUrl) || "Choose a repository";

  function closePanel(restoreFocus = false) {
    setOpen(false);
    if (restoreFocus) toggleRef.current?.focus();
  }

  useEffect(() => {
    if (!open) return;

    function handlePointerDown(event: PointerEvent) {
      if (!rootRef.current?.contains(event.target as Node)) closePanel();
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        closePanel(true);
      }
    }

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  return (
    <div ref={rootRef} className="relative flex min-w-0">
      <button
        ref={toggleRef}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        disabled={disabled}
        className="inline-flex h-9 min-w-0 max-w-full items-center gap-2 self-start rounded-full border border-border bg-raised pl-3 pr-2.5 text-sm text-fg transition-colors hover:border-border-input active:bg-pressed disabled:cursor-not-allowed disabled:opacity-60"
      >
        <RepoIcon className="size-4 shrink-0 text-accent" />
        <span className="sr-only">Repository: </span>
        <span className="truncate font-mono text-[13px]">{name}</span>
        {activeDemo && (
          <span className="shrink-0 rounded-full bg-pressed px-2 text-xs text-fg-2">Demo</span>
        )}
        <ChevronDownIcon
          className={`size-4 shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>

      {open && (
        <div
          id={panelId}
          role="group"
          aria-label="Choose repository"
          className={`absolute left-0 z-30 w-[min(23rem,calc(100vw-2rem))] rounded-2xl border border-border bg-elevated p-3 shadow-2xl shadow-black/50 ${
            placement === "up" ? "bottom-full mb-2" : "top-full mt-2"
          }`}
        >
          <div className="flex flex-col gap-3">
            <div className="flex flex-col gap-0.5">
              <p className="text-xs font-semibold text-fg-2">Repository</p>
              <p className="text-xs leading-relaxed text-muted">
                Pick a demo or paste a public GitHub repo link.
              </p>
            </div>

            <fieldset className="flex flex-col gap-1">
              <legend className="sr-only">Demo repositories</legend>
              {DEMOS.map((demo) => {
                const selected = demo.repoUrl === repoUrl;
                return (
                  <button
                    key={demo.repoUrl}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => {
                      onRepoChange(demo.repoUrl);
                      closePanel(true);
                    }}
                    className={`flex min-h-10 w-full items-center justify-between gap-3 rounded-lg border px-3 py-2 text-left transition-colors ${
                      selected
                        ? "border-accent/60 bg-accent/10 text-fg"
                        : "border-border text-fg-2 hover:bg-raised hover:text-fg"
                    }`}
                  >
                    <span className="min-w-0">
                      <span className="block truncate font-mono text-[13px]">
                        {repoDisplayName(demo.repoUrl)}
                      </span>
                      <span className="block truncate text-[11px] text-muted">{demo.repoUrl}</span>
                    </span>
                    {selected && <CheckIcon className="size-4 shrink-0 text-accent" />}
                  </button>
                );
              })}
            </fieldset>

            <div className="h-px bg-border" />

            <div className="flex flex-col gap-1.5">
              <label htmlFor={inputId} className="text-xs font-medium text-fg-2">
                Public GitHub repository URL
              </label>
              <input
                id={inputId}
                type="text"
                inputMode="url"
                autoComplete="url"
                maxLength={300}
                placeholder="https://github.com/owner/repo"
                value={repoUrl}
                onChange={(event) => onRepoChange(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    closePanel(true);
                  }
                }}
                className="h-10 w-full rounded-lg border border-border-input bg-surface px-3 font-mono text-[13px] text-fg placeholder:text-muted focus-visible:border-accent focus-visible:outline-none"
              />
              <p className="text-[11px] leading-relaxed text-muted">
                Press Enter to apply. Only public repositories are supported.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
