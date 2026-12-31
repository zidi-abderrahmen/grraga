import { useState, useCallback, useRef } from "react";
import { streamComparison } from "../services/repositoryApi.js";
import { errorMessage } from "../utils/errorMessage.js";
import type { Comparison, StreamEvent, StreamProgressEvent } from "../types.js";

export type ComparisonCallbacks = {
  onProgress?: (progress: StreamProgressEvent | null) => void;
  onResult?: (comparison: Comparison) => void;
  onError?: (message: string) => void;
  onSettled?: () => void;
};

export function useComparison() {
  const [loading, setLoading] = useState<boolean>(false);
  const inFlight = useRef(false);

  const submitComparison = useCallback(
    async (repoUrl: string, question: string, callbacks: ComparisonCallbacks = {}): Promise<void> => {
      if (inFlight.current) return;

      if (!repoUrl.trim()) {
        callbacks.onError?.("Enter a public GitHub repo link, like https://github.com/owner/repo.");
        callbacks.onSettled?.();
        return;
      }
      if (!question.trim()) {
        callbacks.onError?.("Enter a question about the repository.");
        callbacks.onSettled?.();
        return;
      }

      inFlight.current = true;
      setLoading(true);
      callbacks.onProgress?.(null);

      try {
        await streamComparison(repoUrl, question, (streamEvent: StreamEvent) => {
          if (streamEvent.type === "progress") {
            callbacks.onProgress?.(streamEvent);
          } else if (streamEvent.type === "result") {
            const comparison = streamEvent.data;
            const simple = comparison.simple;
            const codeAware = comparison.code_aware;
            if (!simple.ok && !codeAware.ok) {
              const messages = [simple, codeAware]
                .map((side) =>
                  side.ok ? "" : errorMessage(side.error, side.status)
                )
                .filter(Boolean);
              callbacks.onError?.([...new Set(messages)].join(" "));
            } else {
              callbacks.onResult?.(comparison);
            }
          } else if (streamEvent.type === "error") {
            callbacks.onError?.(errorMessage(streamEvent.detail, streamEvent.status));
          }
        });
      } catch (err: unknown) {
        let message =
          "Could not reach the server. Please check your network connection and try again.";
        if (err instanceof Error) {
          try {
            const parsed = JSON.parse(err.message) as { detail?: unknown; status?: number };
            if (parsed.detail || parsed.status) {
              message = errorMessage(
                parsed.detail as Parameters<typeof errorMessage>[0],
                parsed.status
              );
            }
          } catch {
            // keep default network message
          }
        }
        callbacks.onError?.(message);
      } finally {
        inFlight.current = false;
        setLoading(false);
        callbacks.onProgress?.(null);
        callbacks.onSettled?.();
      }
    },
    []
  );

  return { loading, submitComparison };
}
