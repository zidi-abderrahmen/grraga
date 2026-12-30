import { STRATEGIES } from "../strategies.js";
import type { SideResult } from "../types.js";
import { githubSourceUrl, type MergedSources } from "../utils/mergeSources.js";
import { ExternalLinkIcon } from "./icons.js";

type Props = {
  merged: MergedSources;
  repository: SideResult | null;
};

export function MergedSourceList({ merged, repository }: Props) {
  const { sources, totalRetrieved } = merged;
  if (sources.length === 0) return null;

  const ref = repository?.commit || repository?.default_branch || "";
  const canLink = Boolean(repository?.owner && repository?.repo && ref);

  return (
    <section aria-labelledby="sources-heading" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h3 id="sources-heading" className="text-sm font-semibold text-fg">
          Sources
        </h3>
        <p className="text-xs text-muted">
          {sources.length} unique of {totalRetrieved} retrieved
          {canLink ? " · opens on GitHub at the cited lines" : ""}
        </p>
      </div>

      <ul className="flex flex-col overflow-hidden rounded-xl border border-border bg-surface">
        {sources.map((source) => {
          const content = (
            <>
              <span className="min-w-0 flex-1 break-all font-mono text-[13px] text-fg">
                {source.path}
                <span className="text-muted">
                  :{source.startLine}–{source.endLine}
                </span>
                {source.symbol && <span className="ml-2 text-fg-2">{source.symbol}</span>}
              </span>
              <span className="flex shrink-0 items-center gap-1.5">
                <span className="sr-only">Found by</span>
                {STRATEGIES.filter((strategy) => source.foundBy.includes(strategy.key)).map(
                  (strategy) => (
                    <span
                      key={strategy.key}
                      className={`rounded-md border px-1.5 py-0.5 text-[11px] font-medium ${strategy.badgeClass}`}
                    >
                      {strategy.title}
                    </span>
                  )
                )}
                {canLink && <ExternalLinkIcon className="ml-1 size-3.5 text-muted" />}
              </span>
            </>
          );

          return (
            <li key={source.key} className="border-b border-border last:border-b-0">
              {canLink && repository ? (
                <a
                  href={githubSourceUrl(repository.owner, repository.repo, ref, source)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2.5 transition-colors hover:bg-elevated focus-visible:-outline-offset-2"
                >
                  {content}
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
              ) : (
                <div className="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2.5">
                  {content}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
