import { useState, useCallback } from "react";
import { streamComparison } from "../services/repositoryApi.js";
import { errorMessage } from "../utils/errorMessage.js";
import type { Comparison, StreamEvent } from "../types.js";

export function useComparison() {
  const [result, setResult] = useState<Comparison | null>(null);
  const [error, setError] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [progress, setProgress] = useState<StreamEvent | null>(null);

  const submitComparison = useCallback(async (repoUrl: string, question: string): Promise<void> => {
    setError("");
    setResult(null);
    setProgress(null);

    if (!repoUrl.trim()) {
      setError("Enter a public GitHub repo link, like https://github.com/owner/repo.");
      return;
    }
    if (!question.trim()) {
      setError("Enter a question about the repository.");
      return;
    }

    setLoading(true);
    try {
      await streamComparison(repoUrl, question, (streamEvent: StreamEvent) => {
        if (streamEvent.type === "progress") {
          setProgress(streamEvent);
        } else if (streamEvent.type === "result") {
          setResult(streamEvent.data);
        } else if (streamEvent.type === "error") {
          setError(errorMessage(streamEvent.detail, streamEvent.status));
        }
      });
    } catch (err: unknown) {
      let message = "Could not reach the server. Please check your network connection and try again.";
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
      setError(message);
    } finally {
      setLoading(false);
      setProgress(null);
    }
  }, []);

  const loadSavedComparison = useCallback((demo: Comparison): void => {
    setError("");
    setProgress(null);
    setResult(demo);
  }, []);

  return { result, error, loading, progress, submitComparison, loadSavedComparison };
}
