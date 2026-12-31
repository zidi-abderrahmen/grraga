import { useCallback, useEffect, useState } from "react";
import { fetchQuota } from "../services/repositoryApi.js";
import type { QuotaInfo } from "../types.js";

export function useQuota() {
  const [quota, setQuota] = useState<QuotaInfo | null>(null);

  const refreshQuota = useCallback(async () => {
    const data = await fetchQuota();
    if (data) setQuota(data);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function loadQuota() {
      const data = await fetchQuota();
      if (!cancelled && data) setQuota(data);
    }
    loadQuota();
    return () => {
      cancelled = true;
    };
  }, []);

  return { quota, refreshQuota };
}
