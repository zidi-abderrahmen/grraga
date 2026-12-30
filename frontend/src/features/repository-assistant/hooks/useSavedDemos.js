import { useState, useEffect, useCallback } from "react";
import { fetchSavedDemos } from "../services/repositoryApi.js";

export function useSavedDemos() {
  const [savedDemos, setSavedDemos] = useState([]);

  useEffect(() => {
    let cancelled = false;
    async function loadSavedDemos() {
      try {
        const data = await fetchSavedDemos();
        if (!cancelled && data && Array.isArray(data?.demos)) {
          setSavedDemos(data.demos);
        }
      } catch {
        // Saved demos are optional; live comparisons still work.
      }
    }
    loadSavedDemos();
    return () => {
      cancelled = true;
    };
  }, []);

  return { savedDemos };
}
