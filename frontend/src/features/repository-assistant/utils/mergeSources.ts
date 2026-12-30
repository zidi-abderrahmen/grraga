import { sideResult } from "./comparisonFormatters.js";
import type { Comparison } from "../types.js";
import type { StrategyKey } from "../strategies.js";

export type MergedSource = {
  key: string;
  path: string;
  startLine: number;
  endLine: number;
  symbol: string | null;
  foundBy: StrategyKey[];
  bestRank: number;
};

export type MergedSources = {
  sources: MergedSource[];
  totalRetrieved: number;
};

export function mergeSources(comparison: Comparison): MergedSources {
  const byKey = new Map<string, MergedSource>();
  let totalRetrieved = 0;

  const sides: [StrategyKey, ReturnType<typeof sideResult>][] = [
    ["simple", sideResult(comparison.simple)],
    ["code_aware", sideResult(comparison.code_aware)],
  ];

  for (const [strategy, result] of sides) {
    if (!result) continue;
    result.chunks.forEach((chunk, rank) => {
      totalRetrieved += 1;
      const key = `${chunk.path}:${chunk.start_line}-${chunk.end_line}`;
      const existing = byKey.get(key);
      if (existing) {
        if (!existing.foundBy.includes(strategy)) existing.foundBy.push(strategy);
        existing.bestRank = Math.min(existing.bestRank, rank);
        existing.symbol = existing.symbol ?? chunk.symbol;
        return;
      }
      byKey.set(key, {
        key,
        path: chunk.path,
        startLine: chunk.start_line,
        endLine: chunk.end_line,
        symbol: chunk.symbol,
        foundBy: [strategy],
        bestRank: rank,
      });
    });
  }

  const sources = [...byKey.values()].sort((a, b) => a.bestRank - b.bestRank);
  return { sources, totalRetrieved };
}

export function githubSourceUrl(
  owner: string,
  repo: string,
  ref: string,
  source: Pick<MergedSource, "path" | "startLine" | "endLine">
): string {
  const encodedPath = source.path.split("/").map(encodeURIComponent).join("/");
  return `https://github.com/${encodeURIComponent(owner)}/${encodeURIComponent(
    repo
  )}/blob/${encodeURIComponent(ref)}/${encodedPath}#L${source.startLine}-L${source.endLine}`;
}
