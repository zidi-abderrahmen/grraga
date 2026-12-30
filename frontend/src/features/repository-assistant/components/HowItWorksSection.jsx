export function HowItWorksSection() {
  return (
    <section className="panel how-it-works" aria-labelledby="how-heading">
      <h2 id="how-heading">How it works</h2>
      <ul>
        <li>
          <strong>Retrieval:</strong> files are split into chunks and embedded
          with bge-small; your question retrieves the top 5 chunks. Simple
          splits by lines. Code-aware uses Python Tree-sitter to keep
          functions and classes together; other languages currently fall back
          to line splitting.
        </li>
        <li>
          <strong>Answers:</strong> Groq is tried first; OpenRouter is only
          used when Groq returns 429 or fails. Both providers failing shows a
          clear error. Compare mode warns when the two sides used different
          models, because that is not a fair comparison.
        </li>
        <li>
          <strong>Limits and demos:</strong> each visitor gets 5 live model
          calls per UTC day (a compare uses 2). Saved markupsafe demos are
          free. Bad, private, or too-large repo links are rejected with a
          clear message without spending model calls.
        </li>
        <li>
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
