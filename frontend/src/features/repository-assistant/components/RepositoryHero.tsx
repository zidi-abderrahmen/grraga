export function RepositoryHero() {
  return (
    <header className="mb-5">
      <p className="m-0 text-[0.8rem] font-bold tracking-wider uppercase text-[#0969da]">
        GitHub Repository RAG Assistant
      </p>
      <h1 className="mt-0 mb-3 text-[clamp(1.6rem,4vw,2.35rem)] font-semibold tracking-[-0.02em]">
        Ask a public repo a question. Compare chunking modes with cited sources.
      </h1>
      <p className="max-w-[72ch] text-[#57606a] text-[1.02rem]">
        Compare <strong>Simple</strong> line chunks and <strong>Code-aware</strong>{" "}
        function/class chunks side by side. Every answer cites the retrieved
        file and line numbers.
      </p>
    </header>
  );
}
