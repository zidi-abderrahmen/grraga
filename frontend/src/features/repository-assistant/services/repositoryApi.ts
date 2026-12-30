import type { SavedDemosResponse, StreamEvent } from "../types.js";

const API_BASE_URL = __API_BASE_URL__.replace(/\/+$/, "");

export async function fetchSavedDemos(): Promise<SavedDemosResponse | null> {
  const response = await fetch(`${API_BASE_URL}/api/repo/compare/demos`);
  if (!response.ok) return null;
  const data: SavedDemosResponse = await response.json();
  return data;
}

export async function streamComparison(
  repoUrl: string,
  question: string,
  onEvent: (event: StreamEvent) => void
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/repo/compare/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_url: repoUrl, question, top_k: 5 }),
  });

  if (!response.ok) {
    let data: { detail?: unknown; status?: number } | null = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    throw new Error(JSON.stringify({ detail: data?.detail, status: response.status }));
  }

  if (!response.body) {
    throw new Error("Streaming response is not supported.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const handleLine = (line: string) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    const streamEvent = JSON.parse(trimmed) as StreamEvent;
    onEvent(streamEvent);
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newlineIndex = buffer.indexOf("\n");
    while (newlineIndex !== -1) {
      handleLine(buffer.slice(0, newlineIndex));
      buffer = buffer.slice(newlineIndex + 1);
      newlineIndex = buffer.indexOf("\n");
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) handleLine(buffer);
}
