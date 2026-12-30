import { useId, useRef, useState } from "react";
import { useMediaQuery } from "../hooks/useMediaQuery.js";
import { STRATEGIES, strategySide, type StrategyKey } from "../strategies.js";
import type { Comparison } from "../types.js";
import { AnswerPanel } from "./AnswerPanel.js";

type Props = {
  comparison: Comparison;
};

export function AnswerComparison({ comparison }: Props) {
  const isWide = useMediaQuery("(min-width: 1024px)");
  const [active, setActive] = useState<StrategyKey>("simple");
  const baseId = useId();
  const tabRefs = useRef<Record<StrategyKey, HTMLButtonElement | null>>({
    simple: null,
    code_aware: null,
  });

  if (isWide) {
    return (
      <div className="grid grid-cols-2 items-start gap-4">
        {STRATEGIES.map((strategy) => (
          <AnswerPanel
            key={strategy.key}
            strategy={strategy}
            side={strategySide(comparison, strategy.key)}
          />
        ))}
      </div>
    );
  }

  function focusTab(key: StrategyKey) {
    setActive(key);
    tabRefs.current[key]?.focus();
  }

  const activeStrategy = STRATEGIES.find((strategy) => strategy.key === active) ?? STRATEGIES[0];

  return (
    <div className="flex flex-col gap-3">
      <div
        role="tablist"
        aria-label="Answer strategy"
        className="grid grid-cols-2 gap-1 rounded-xl border border-border bg-surface p-1"
        onKeyDown={(event) => {
          if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
          event.preventDefault();
          focusTab(active === "simple" ? "code_aware" : "simple");
        }}
      >
        {STRATEGIES.map((strategy) => {
          const selected = strategy.key === active;
          return (
            <button
              key={strategy.key}
              ref={(node) => {
                tabRefs.current[strategy.key] = node;
              }}
              id={`${baseId}-tab-${strategy.key}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`${baseId}-panel`}
              tabIndex={selected ? 0 : -1}
              onClick={() => setActive(strategy.key)}
              className={`flex min-h-11 items-center justify-center gap-2 rounded-lg text-sm font-medium transition-colors ${
                selected ? "bg-pressed text-fg" : "text-fg-2 hover:bg-raised"
              }`}
            >
              <span aria-hidden="true" className={`size-2 rounded-full ${strategy.dotClass}`} />
              {strategy.title}
            </button>
          );
        })}
      </div>
      <div
        id={`${baseId}-panel`}
        role="tabpanel"
        aria-labelledby={`${baseId}-tab-${active}`}
      >
        <AnswerPanel
          strategy={activeStrategy}
          side={strategySide(comparison, activeStrategy.key)}
          showHeading={false}
        />
      </div>
    </div>
  );
}
