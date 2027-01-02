import { useMemo } from "react";
import { formatIndexing, primaryResult } from "../utils/comparisonFormatters.js";
import { mergeSources } from "../utils/mergeSources.js";
import type { Comparison } from "../types.js";
import { AnswerComparison } from "./AnswerComparison.js";
import { ChunkInspector } from "./ChunkInspector.js";
import { CollapsibleWarning } from "./CollapsibleWarning.js";
import { MergedSourceList } from "./MergedSourceList.js";

type Props = {
  comparison: Comparison;
};

export function ComparisonResult({ comparison }: Props) {
  const primary = primaryResult(comparison);
  const merged = useMemo(() => mergeSources(comparison), [comparison]);

  return (
    <section aria-label="Comparison result" className="flex flex-col gap-5">
      {primary && (
        <div className="flex flex-col gap-1">
          <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm">
            <span className="font-mono font-medium text-fg">
              {primary.owner}/{primary.repo}
            </span>
            <span className="text-muted">
              {primary.file_count} files · {primary.chunk_count} chunks · branch{" "}
              <span className="font-mono">{primary.default_branch}</span>
            </span>
          </p>
          {primary.indexing && (
            <p className="text-xs leading-relaxed text-muted">
              {formatIndexing(primary.indexing, primary.commit)}
            </p>
          )}
        </div>
      )}

      {comparison.saved && (
        <p role="status" className="rounded-lg bg-success/10 px-3 py-2.5 text-sm text-success">
          Saved result
          {comparison.saved_at ? ` from ${comparison.saved_at}` : ""}
          {comparison.model ? ` · model ${comparison.model}` : ""}. Free: loaded without calling a
          model.
        </p>
      )}

      {comparison.warning && (
        <CollapsibleWarning label="Warning">
          <p>{comparison.warning}</p>
        </CollapsibleWarning>
      )}

      {comparison.note && (
        <p role="status" className="rounded-lg bg-raised px-3 py-2.5 text-sm text-fg-2">
          {comparison.note}
        </p>
      )}

      <AnswerComparison comparison={comparison} />
      <MergedSourceList merged={merged} repository={primary} />
      <ChunkInspector comparison={comparison} />
    </section>
  );
}
