import type { SavedDemo } from "../types.js";

type Props = {
  savedDemos: SavedDemo[];
  onSelectDemo: (demo: SavedDemo) => void;
  loading: boolean;
};

export function SavedDemosSection({ savedDemos, onSelectDemo, loading }: Props) {
  if (!savedDemos || savedDemos.length === 0) return null;

  const savedButtonClasses =
    "flex flex-col items-start gap-[0.25rem] w-full text-left bg-white border border-[#54aeff] rounded-[8px] px-[0.75rem] py-[0.75rem] cursor-pointer min-h-[2.5rem] font-semibold hover:bg-[#f0f8ff] disabled:cursor-not-allowed disabled:opacity-60 resp-flex-full";

  return (
    <section className="bg-white border border-[#54aeff] rounded-[12px] p-[1.15rem] mb-4 shadow-[0_1px_2px_rgba(31,35,40,0.04)] bg-[linear-gradient(180deg,#f6fbff_0%,#ffffff_100%)] resp-panel" aria-labelledby="saved-demos-heading">
      <div className="flex flex-wrap justify-between gap-[0.75rem] mb-[0.85rem]">
        <div>
          <h2 id="saved-demos-heading" className="flex flex-wrap items-center gap-[0.5rem]">
            Saved markupsafe comparisons <span className="inline-block rounded-full px-[0.55rem] py-[0.15rem] bg-[#ddf4ff] text-[#0550ae] text-[0.75rem] font-bold tracking-[0.01em]">Free</span>
          </h2>
          <p className="text-[#57606a] text-[0.9rem] mt-0">
            One click loads saved Simple vs Code-aware answers. No model
            call, no daily limit, works even if providers are rate-limited.
          </p>
        </div>
      </div>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(230px,1fr))] gap-[0.5rem] resp-grid-1">
        {savedDemos.map((demo) => (
          <button
            type="button"
            key={demo.id || demo.question}
            onClick={() => onSelectDemo(demo)}
            disabled={loading}
            className={savedButtonClasses}
          >
            <span>{demo.question}</span>
            <small className="text-[#57606a] font-normal">
              Saved {demo.saved_at} · {demo.model}
            </small>
          </button>
        ))}
      </div>
    </section>
  );
}
