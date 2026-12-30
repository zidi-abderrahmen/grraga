export function HowItWorksSection() {
  return (
    <section className="bg-white border border-[#d0d7de] rounded-[12px] p-[1.15rem] mb-4 shadow-[0_1px_2px_rgba(31,35,40,0.04)] resp-panel" aria-labelledby="how-heading">
      <h2 id="how-heading" className="mt-0 mb-[0.4rem] text-[clamp(1.15rem,2.4vw,1.4rem)]">
        How it works
      </h2>
      <ul className="mt-[0.5rem] pl-5 mb-0">
        <li className="mb-[0.55rem]">
          <strong>Retrieval:</strong> files are split into chunks and embedded
          with bge-small; your question retrieves the top 5 chunks. Simple
          splits by lines. Code-aware uses Python Tree-sitter to keep
          functions and classes together; other languages currently fall back
          to line splitting.
        </li>
        <li className="mb-[0.55rem]">
          <strong>Answers:</strong> Groq is tried first; OpenRouter is only
          used when Groq returns 429 or fails. Both providers failing shows a
          clear error. Compare mode warns when the two sides used different
          models, because that is not a fair comparison.
        </li>
        <li className="mb-[0.55rem]">
          <strong>Limits and demos:</strong> each visitor gets 5 live model
          calls per UTC day (a compare uses 2). Saved markupsafe demos are
          free. Bad, private, or too-large repo links are rejected with a
          clear message without spending model calls.
        </li>
        <li className="mb-[0.55rem]">
          <strong>Eval result (honest):</strong> on 10 pre-written markupsafe
          retrieval questions, both Simple and Code-aware found the expected
          chunk in the top 5 for 7/10 (MRR 0.3617 Simple, 0.3917 Code-aware).
          Both missed <code>Markup.format</code>, <code>Markup.__add__</code>{" "}
          and <code>Markup.__mod__</code> in the top 5. An embed-header
          experiment lowered top-5 hits to 6/10 and was reverted. This is a
          small retrieval-only check, not a broad quality claim.
        </li>
      </ul>
    </section>
  );
}
