import { DEMOS } from "../demoRepositories.js";

type Props = {
  repoUrl: string;
  question: string;
  onRepoChange: (value: string) => void;
  onQuestionChange: (value: string) => void;
  onSubmit: (event: React.FormEvent<HTMLFormElement>) => void;
  loading: boolean;
};

export function RepositoryQuestionForm({
  repoUrl,
  question,
  onRepoChange,
  onQuestionChange,
  onSubmit,
  loading,
}: Props) {
  const inputClasses =
    "w-full px-[0.75rem] py-[0.65rem] border border-[#afb8c1] rounded-[8px] bg-white font-inherit focus:outline-2 focus:outline-[#0969da] focus:outline-offset-[1px] focus:border-[#0969da]";
  const buttonClasses =
    "cursor-pointer min-h-[2.5rem] px-[0.85rem] py-[0.5rem] border border-[#afb8c1] rounded-[8px] bg-[#f6f8fa] text-[#1f2328] font-inherit font-semibold hover:bg-[#eaeef2] disabled:cursor-not-allowed disabled:opacity-60";
  const primaryButtonClasses =
    "cursor-pointer min-h-[2.5rem] px-[1.1rem] py-[0.5rem] border border-[#0969da] rounded-[8px] bg-[#0969da] text-white font-inherit font-semibold hover:bg-[#0550ae] disabled:cursor-not-allowed disabled:opacity-60";

  return (
    <section className="bg-white border border-[#afb8c1] rounded-[12px] p-[1.15rem] mb-4 shadow-[0_1px_2px_rgba(31,35,40,0.04)] resp-panel" aria-labelledby="live-heading">
      <div className="flex flex-wrap justify-between gap-[0.75rem] mb-[0.85rem]">
        <div>
          <h2 id="live-heading" className="flex flex-wrap items-center gap-[0.5rem]">
            Compare Simple vs Code-aware live <span className="inline-block rounded-full px-[0.55rem] py-[0.15rem] bg-[#ddf4ff] text-[#0550ae] text-[0.75rem] font-bold tracking-[0.01em]">2 calls</span>
          </h2>
          <p className="text-[#57606a] text-[0.9rem] mt-0">
            Limit: 5 live model calls per visitor per day. A live compare asks
            both modes, so it uses 2 calls. Saved demos are always free.
          </p>
        </div>
      </div>

      <form onSubmit={onSubmit}>
        <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-[0.9rem] resp-grid-1">
          <div className="mb-[0.9rem]">
            <label htmlFor="repo-url" className="block font-semibold mb-[0.3rem]">Public GitHub repo link</label>
            <input
              id="repo-url"
              type="text"
              inputMode="url"
              autoComplete="url"
              maxLength={300}
              placeholder="https://github.com/owner/repo"
              value={repoUrl}
              onChange={(event) => onRepoChange(event.target.value)}
              className={inputClasses}
            />
          </div>

          <div className="mb-[0.9rem]">
            <label htmlFor="question" className="block font-semibold mb-[0.3rem]">Question</label>
            <input
              id="question"
              type="text"
              maxLength={500}
              placeholder="Where are retries handled?"
              value={question}
              onChange={(event) => onQuestionChange(event.target.value)}
              className={inputClasses}
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-[0.5rem] mb-[0.9rem]">
          <span className="text-[#57606a] text-[0.9rem] font-semibold">Quick-fill a demo repo link:</span>
          <div className="flex flex-wrap gap-[0.5rem]">
            {DEMOS.map((demo) => (
              <button
                type="button"
                key={demo.repoUrl}
                onClick={() => onRepoChange(demo.repoUrl)}
                disabled={loading}
                className={`${buttonClasses} resp-flex-full`}
              >
                Use demo: {demo.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-[0.75rem] resp-actions-stretch mb-[0.9rem]">
          <button type="submit" className={`${primaryButtonClasses} resp-primary-full`} disabled={loading}>
            {loading ? "Comparing Simple and Code-aware..." : "Compare answers"}
          </button>
          <span className="text-[#57606a] text-[0.9rem] mt-0 flex-[1_1_260px]">
            Groq answers first; OpenRouter is only used if Groq returns 429 or
            fails. Answers show the model and provider used.
          </span>
        </div>
      </form>
    </section>
  );
}
