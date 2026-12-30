import type { Comparison } from "./types.js";

export type StrategyKey = "simple" | "code_aware";

export type Strategy = {
  key: StrategyKey;
  title: string;
  summary: string;
  textClass: string;
  dotClass: string;
  badgeClass: string;
};

export const STRATEGIES: Strategy[] = [
  {
    key: "simple",
    title: "Simple",
    summary: "Line-based chunks",
    textClass: "text-simple",
    dotClass: "bg-simple",
    badgeClass: "border-simple/40 text-simple",
  },
  {
    key: "code_aware",
    title: "Code-aware",
    summary: "Function and class chunks",
    textClass: "text-code",
    dotClass: "bg-code",
    badgeClass: "border-code/40 text-code",
  },
];

export function strategySide(comparison: Comparison, key: StrategyKey) {
  return key === "simple" ? comparison.simple : comparison.code_aware;
}
