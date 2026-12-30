import { useState, useCallback } from "react";
import { streamComparison } from "../services/repositoryApi.js";
import { errorMessage } from "../utils/errorMessage.js";

export function useComparison() {
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(null);

  const submitComparison = useCallback(async (repoUrl, question) => {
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
      await streamComparison(repoUrl, question, (streamEvent) => {
        if (streamEvent.type === "progress") {
          setProgress(streamEvent);
        } else if (streamEvent.type === "result") {
          setResult(streamEvent.data);
        } else if (streamEvent.type === "error") {
          setError(errorMessage(streamEvent.detail, streamEvent.status));
        }
      });
    } catch (err) {
      let message = "Could not reach the server. Please check your network connection and try again.";
      try {
        const parsed = JSON.parse(err.message);
        if (parsed.detail || parsed.status) {
          message = errorMessage(parsed.detail, parsed.status);
        }
      } catch {
        // keep default network message
      }
      setError(message);
    } finally {
      setLoading(false);
      setProgress(null);
    }
  }, []);

  const loadSavedComparison = useCallback((demo) => {
    setError("");
    setProgress(null);
    setResult(demo);
  }, []);

  return { result, error, loading, progress, submitComparison, loadSavedComparison };
}
