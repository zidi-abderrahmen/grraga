import type { StreamErrorEvent } from "../types.js";

type ErrorDetail = StreamErrorEvent["detail"];

function sanitizeQuotaMessage(message: string): string {
  return message
    .replace(/\bcompare mode uses\b/i, "A comparison uses")
    .replace(/\btry a single answer or come back after midnight UTC\./i, "try again after midnight UTC.")
    .replace(/\btry a single answer\b/gi, "try again later");
}

export function errorMessage(detail: ErrorDetail | undefined, status: number | undefined): string {
  if (typeof detail === "string" && detail) return sanitizeQuotaMessage(detail);
  if (Array.isArray(detail)) {
    const messages: string[] = [];
    for (const item of detail) {
      const msg = typeof item === "string" ? item : (item as { msg?: string } | undefined)?.msg;
      if (typeof msg === "string" && msg) messages.push(msg);
    }
    if (messages.length > 0) return sanitizeQuotaMessage(messages.join(" "));
  }
  if (status === 429) {
    return "Limit reached (429). Saved demos are free; please try again later.";
  }
  if (status === 413) {
    return "Repository is too large to index. Try a smaller public repository.";
  }
  if (status === 404) {
    return "Repository not found or private. Only public repositories are supported.";
  }
  if (status === 400) {
    return "Check the GitHub repo link and question, then try again.";
  }
  if (status !== undefined && status >= 500) {
    return "The model providers failed. Please try again later.";
  }
  return `Request failed (HTTP ${status ?? "unknown"}).`;
}
