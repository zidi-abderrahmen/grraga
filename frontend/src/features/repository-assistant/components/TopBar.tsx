import type { Ref } from "react";
import { InfoIcon, PlusIcon } from "./icons.js";

type Props = {
  helpButtonRef: Ref<HTMLButtonElement>;
  onOpenHelp: () => void;
  onNewComparison?: () => void;
};

const ghostButton =
  "inline-flex h-10 items-center gap-2 rounded-lg px-3 text-sm font-medium text-fg-2 transition-colors hover:bg-raised hover:text-fg active:bg-pressed";

export function TopBar({ helpButtonRef, onOpenHelp, onNewComparison }: Props) {
  return (
    <header className="sticky top-0 z-20 border-b border-border bg-background/85 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex min-w-0 items-center gap-2">
          <img src="/favicon.ico" alt="" className="size-5 shrink-0" />
          <span className="font-mono text-sm font-semibold tracking-tight text-fg">GRRAGA</span>
          <span className="hidden truncate text-sm text-muted sm:inline">
            <span className="text-simple">Simple</span>
            {" vs "}
            <span className="text-code">Code-aware</span>
            {" retrieval"}
          </span>
        </div>
        <div className="flex items-center gap-1">
          {onNewComparison && (
            <button type="button" onClick={onNewComparison} className={ghostButton}>
              <PlusIcon />
              <span className="max-sm:sr-only">New comparison</span>
            </button>
          )}
          <button
            ref={helpButtonRef}
            type="button"
            onClick={onOpenHelp}
            className={ghostButton}
            aria-haspopup="dialog"
          >
            <InfoIcon />
            <span className="max-sm:sr-only">How it works</span>
          </button>
        </div>
      </div>
    </header>
  );
}
