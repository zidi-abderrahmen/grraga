import { modeLabel, providerLabel } from "../utils/comparisonFormatters.js";
import { errorMessage } from "../utils/errorMessage.js";

export function ComparisonColumn({ title, side }) {
  const result = side?.ok && side.result ? side.result : null;
  return (
    <section className="compare-column" aria-label={`${title} result`}>
      <h2>{title}</h2>
      {!side?.ok || !result ? (
        <p role="alert" className="side-error">
          {errorMessage(side?.error, side?.status)}
        </p>
      ) : (
        <>
          <p className="side-meta">
            Mode: {modeLabel(side.mode)}
            {result.model ? ` · Model: ${result.model}` : ""}
            {result.provider
              ? ` · Provider: ${providerLabel(result.provider)}`
              : ""}
          </p>

          {result.warnings?.length > 0 && (
            <section role="alert" aria-label={`${title} warnings`}>
              <h3>Warnings</h3>
              <ul>
                {result.warnings.map((warning, index) => (
                  <li key={index}>{warning}</li>
                ))}
              </ul>
            </section>
          )}

          <section>
            <h3>Answer</h3>
            <pre>{result.answer}</pre>
            {result.usage && (
              <p className="tokens">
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
            <h3>Retrieved chunks ({result.chunks.length})</h3>
            {result.chunks.length === 0 ? (
              <p>No chunks were sent to the model.</p>
            ) : (
              <ol>
                {result.chunks.map((chunk) => (
                  <li key={`${chunk.label}-${chunk.path}-${chunk.start_line}`}>
                    <h4>
                      [{chunk.label}] {chunk.path}:{chunk.start_line}-
                      {chunk.end_line}
                      {chunk.symbol ? ` — ${chunk.symbol}` : " — (no symbol)"}{" "}
                      (score {chunk.score.toFixed(3)}
                      {chunk.truncated ? ", truncated" : ""})
                    </h4>
                    <pre>{chunk.text}</pre>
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
