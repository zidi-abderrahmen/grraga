import { useId, useRef, useState } from "react";
import { DEMOS } from "../demoRepositories.js";
import { repoDisplayName } from "../utils/repoDisplayName.js";
import { ChevronDownIcon, RepoIcon } from "./icons.js";

type Props = {
  repoUrl: string;
  onRepoChange: (value: string) => void;
  disabled: boolean;
};

export function RepoPicker({ repoUrl, onRepoChange, disabled }: Props) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const inputId = useId();
  const toggleRef = useRef<HTMLButtonElement>(null);

  const activeDemo = DEMOS.find((demo) => demo.repoUrl === repoUrl);
  const name = repoDisplayName(repoUrl) || "Choose a repository";

  function closePanel() {
    setOpen(false);
    toggleRef.current?.focus();
  }

  return (
    <div className="flex flex-col gap-2">
      <button
        ref={toggleRef}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        disabled={disabled}
        className="inline-flex h-9 max-w-full items-center gap-2 self-start rounded-full border border-border bg-raised pl-3 pr-2.5 text-sm text-fg transition-colors hover:border-border-input active:bg-pressed disabled:cursor-not-allowed disabled:opacity-60"
      >
        <RepoIcon className="size-4 shrink-0 text-accent" />
        <span className="sr-only">Repository: </span>
        <span className="truncate font-mono text-[13px]">{name}</span>
        {activeDemo && (
          <span className="rounded-full bg-pressed px-2 text-xs text-fg-2">Demo</span>
        )}
        <ChevronDownIcon
          className={`size-4 shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>

      {open && (
        <div
          id={panelId}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.stopPropagation();
              closePanel();
            }
          }}
          className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-3"
        >
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-xs font-medium text-muted">Demo repositories</legend>
            <div className="flex flex-wrap gap-2">
              {DEMOS.map((demo) => {
                const selected = demo.repoUrl === repoUrl;
                return (
                  <button
                    key={demo.repoUrl}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => {
                      onRepoChange(demo.repoUrl);
                      closePanel();
                    }}
                    className={`inline-flex min-h-10 items-center rounded-lg border px-3 font-mono text-[13px] transition-colors ${
                      selected
                        ? "border-accent/60 bg-accent/10 text-fg"
                        : "border-border text-fg-2 hover:bg-raised hover:text-fg"
                    }`}
                  >
                    {repoDisplayName(demo.repoUrl)}
                  </button>
                );
              })}
            </div>
          </fieldset>

          <div className="flex flex-col gap-1.5">
            <label htmlFor={inputId} className="text-xs font-medium text-muted">
              Or paste a public GitHub repo link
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
                  closePanel();
                }
              }}
              className="h-10 w-full rounded-lg border border-border-input bg-elevated px-3 font-mono text-[13px] text-fg placeholder:text-muted"
            />
          </div>
        </div>
      )}
    </div>
  );
}
