import { useId, useState, type ReactNode } from "react";
import { AlertIcon, ChevronDownIcon } from "./icons.js";

type Props = {
  label: string;
  children: ReactNode;
};

export function CollapsibleWarning({ label, children }: Props) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  return (
    <div className="rounded-lg bg-warning/10 text-sm text-warning">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center gap-2 px-3 py-2.5 text-left transition-colors hover:bg-warning/10 focus-visible:-outline-offset-2"
      >
        <AlertIcon className="size-4 shrink-0" />
        <span className="min-w-0 flex-1 font-medium">{label}</span>
        <ChevronDownIcon
          className={`size-4 shrink-0 transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open && (
        <div id={panelId} className="px-3 pb-3 pl-9 leading-relaxed">
          {children}
        </div>
      )}
    </div>
  );
}
