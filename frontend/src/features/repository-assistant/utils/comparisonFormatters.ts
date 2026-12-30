import type { Comparison, ComparisonSide, IndexingInfo, SideResult } from "../types.js";

export function formatIndexing(indexing: IndexingInfo | null | undefined, commit: string | null | undefined): string {
  if (!indexing) return "";
  const timings = indexing.timings || {};
  const seconds = (value: number | undefined | null) => Number(value || 0).toFixed(2);
  const phases = [
    `download ${seconds(timings.download_seconds)}s`,
    `chunking ${seconds(timings.chunking_seconds)}s`,
    `embedding ${seconds(timings.embedding_seconds)}s`,
  ].join(", ");
  const shortCommit = commit ? `, commit ${commit.slice(0, 8)}` : "";

  if (indexing.source === "built") {
    return `Indexed in ${seconds(timings.total_seconds)}s (${phases}${shortCommit}).`;
  }
  const source =
    indexing.source === "prebuilt"
      ? "pre-built demo index"
      : indexing.source === "disk"
        ? "saved disk index"
        : "in-memory index";
  return `Loaded ${source} in ${seconds(indexing.load_seconds)}s; original indexing took ${seconds(
    timings.total_seconds
  )}s (${phases}${shortCommit}).`;
}

export function modeLabel(mode: string): string {
  return mode === "code-aware" ? "Code-aware" : "Simple";
}

export function providerLabel(provider: string | null | undefined): string {
  if (provider === "groq") return "Groq";
  if (provider === "openrouter") return "OpenRouter";
  return provider ?? "";
}

export function sideResult(side: ComparisonSide | undefined): SideResult | null {
  return side?.ok && side.result ? side.result : null;
}

export function primaryResult(comparison: Comparison | undefined): SideResult | null {
  return sideResult(comparison?.simple) || sideResult(comparison?.code_aware);
}
