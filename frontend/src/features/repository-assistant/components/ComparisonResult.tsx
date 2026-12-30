import { ComparisonColumn } from "./ComparisonColumn.js";
import { formatIndexing, primaryResult } from "../utils/comparisonFormatters.js";
import type { Comparison } from "../types.js";

type Props = {
  comparison: Comparison;
};

export function ComparisonResult({ comparison }: Props) {
  const primary = primaryResult(comparison);
  return (
    <section className="bg-white border border-[#d0d7de] rounded-[12px] p-[1.15rem] mb-4 shadow-[0_1px_2px_rgba(31,35,40,0.04)] resp-panel" aria-label="Comparison result">
      {comparison.saved && (
        <p className="rounded-[8px] px-[0.85rem] py-[0.7rem] mb-[0.75rem] font-semibold bg-[#ddf4ff] border border-[#54aeff]" role="status">
          Saved result · date {comparison.saved_at} · model {comparison.model}.
          Free: loaded without calling a model.
        </p>
      )}

      {comparison.warning && (
        <p className="rounded-[8px] px-[0.85rem] py-[0.7rem] mb-[0.75rem] font-semibold bg-[#fff8c5] border border-[#d4a72c]" role="alert">
          {comparison.warning}
        </p>
      )}

      <div>
        {primary && (
          <h2 className="mt-0">
            {primary.owner}/{primary.repo} ({primary.file_count} files,{" "}
            {primary.chunk_count} chunks, branch: {primary.default_branch})
          </h2>
        )}
        {primary && (
          <p className="text-[#57606a] text-[0.9rem] mt-0">
            {formatIndexing(primary.indexing, primary.commit)}
          </p>
        )}
        <p className="mb-[0.6rem]">
          <strong>Question:</strong> {comparison.question}
        </p>
      </div>

      <div className="grid grid-cols-[repeat(2,minmax(0,1fr))] gap-[1rem] items-start mt-[0.9rem] resp-grid-1">
        <ComparisonColumn title="Simple" side={comparison.simple} />
        <ComparisonColumn title="Code-aware" side={comparison.code_aware} />
      </div>
    </section>
  );
}
