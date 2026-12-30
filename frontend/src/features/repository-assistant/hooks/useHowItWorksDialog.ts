import { useCallback, useEffect, useRef } from "react";

const SEEN_KEY = "grraga:howItWorksSeen";

function hasSeenDialog(): boolean {
  try {
    return window.localStorage.getItem(SEEN_KEY) === "1";
  } catch {
    return false;
  }
}

function markDialogSeen(): void {
  try {
    window.localStorage.setItem(SEEN_KEY, "1");
  } catch {
    // Storage can be unavailable (private mode); the dialog just reappears next visit.
  }
}

export function useHowItWorksDialog() {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  const open = useCallback(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  const close = useCallback(() => {
    dialogRef.current?.close();
  }, []);

  const handleClosed = useCallback(() => {
    markDialogSeen();
    triggerRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!hasSeenDialog()) open();
  }, [open]);

  return { dialogRef, triggerRef, open, close, handleClosed };
}
