export function RepositoryHero() {
  return (
    <header className="hero">
      <p className="eyebrow">GitHub Repository RAG Assistant</p>
      <h1>Ask a public repo a question. Compare chunking modes with cited sources.</h1>
      <p className="lede">
        Compare <strong>Simple</strong> line chunks and <strong>Code-aware</strong>{" "}
        function/class chunks side by side. Every answer cites the retrieved
        file and line numbers.
      </p>
    </header>
  );
}
