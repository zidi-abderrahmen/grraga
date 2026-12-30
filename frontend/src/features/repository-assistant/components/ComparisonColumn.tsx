import { modeLabel, providerLabel } from "../utils/comparisonFormatters.js";
import { errorMessage } from "../utils/errorMessage.js";
import type { ComparisonSide, SideResult } from "../types.js";

type Props = {
  title: string;
  side: ComparisonSide;
};

export function ComparisonColumn({ title, side }: Props) {
  const result: SideResult | null = side.ok && side.result ? side.result : null;
  return (
    <section className="min-w-0 border border-[#d0d7de] rounded-[10px] p-[0.9rem] bg-white resp-column-pad" aria-label={`${title} result`}>
      <h2 className="mt-0">{title}</h2>
      {!side.ok || !result ? (
        <p role="alert" className="rounded-[8px] px-[0.7rem] py-[0.7rem] bg-[#ffebe9] border border-[#ff8182] text-[#82071e] font-semibold">
          {errorMessage(side.ok ? undefined : side.error, side.ok ? undefined : side.status)}
        </p>
      ) : (
        <>
          <p className="text-[#57606a] text-[0.88rem] break-anywhere">
            Mode: {modeLabel(side.mode)}
            {result.model ? ` · Model: ${result.model}` : ""}
            {result.provider
              ? ` · Provider: ${providerLabel(result.provider)}`
              : ""}
          </p>

          {result.warnings?.length > 0 && (
            <section role="alert" aria-label={`${title} warnings`}>
              <h3 className="mt-4 mb-[0.4rem] text-base">Warnings</h3>
              <ul>
                {result.warnings.map((warning, index) => (
                  <li key={index}>{warning}</li>
                ))}
              </ul>
            </section>
          )}

          <section>
            <h3 className="mt-4 mb-[0.4rem] text-base">Answer</h3>
            <pre className="whitespace-pre-wrap break-anywhere bg-[#f6f8fa] border border-[#eaeef2] px-[0.65rem] py-[0.65rem] rounded-[8px] overflow-x-auto text-[0.88rem] resp-pre">{result.answer}</pre>
            {result.usage && (
              <p className="text-[#57606a] text-[0.88rem] break-anywhere">
                Tokens: prompt {result.usage.prompt_tokens}, completion{" "}
                {result.usage.completion_tokens}, total{" "}
                {result.usage.total_tokens}
                {result.finish_reason ? ` (finish: ${result.finish_reason})` : ""}
                {typeof result.request_tokens_estimate === "number"
                  ? ` · request estimate ${result.request_tokens_estimate}`
                  : ""}
              </p>
            )}
          </section>

          <section>
            <h3 className="mt-4 mb-[0.4rem] text-base">
              Retrieved chunks ({result.chunks.length})
            </h3>
            {result.chunks.length === 0 ? (
              <p>No chunks were sent to the model.</p>
            ) : (
              <ol className="pl-5">
                {result.chunks.map((chunk) => (
                  <li key={`${chunk.label}-${chunk.path}-${chunk.start_line}`} className="mb-[0.55rem]">
                    <h4 className="mt-3 mb-[0.35rem] break-anywhere text-[0.9rem]">
                      [{chunk.label}] {chunk.path}:{chunk.start_line}-
                      {chunk.end_line}
                      {chunk.symbol ? ` — ${chunk.symbol}` : " — (no symbol)"}{" "}
                      (score {chunk.score.toFixed(3)}
                      {chunk.truncated ? ", truncated" : ""})
                    </h4>
                    <pre className="whitespace-pre-wrap break-anywhere bg-[#f6f8fa] border border-[#eaeef2] px-[0.65rem] py-[0.65rem] rounded-[8px] overflow-x-auto text-[0.88rem] resp-pre">{chunk.text}</pre>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </>
      )}
    </section>
  );
}
