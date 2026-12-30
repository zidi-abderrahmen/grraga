import { useState } from "react";
import { useComparison } from "./features/repository-assistant/hooks/useComparison.js";
import { useSavedDemos } from "./features/repository-assistant/hooks/useSavedDemos.js";
import { RepositoryHero } from "./features/repository-assistant/components/RepositoryHero.js";
import { SavedDemosSection } from "./features/repository-assistant/components/SavedDemosSection.js";
import { RepositoryQuestionForm } from "./features/repository-assistant/components/RepositoryQuestionForm.js";
import { ComparisonProgress } from "./features/repository-assistant/components/ComparisonProgress.js";
import { ComparisonResult } from "./features/repository-assistant/components/ComparisonResult.js";
import { HowItWorksSection } from "./features/repository-assistant/components/HowItWorksSection.js";
import type { SavedDemo, StreamProgressEvent } from "./features/repository-assistant/types.js";

export default function App() {
  const [repoUrl, setRepoUrl] = useState("");
  const [question, setQuestion] = useState("");

  const { result, error, loading, progress, submitComparison, loadSavedComparison } =
    useComparison();

  const { savedDemos } = useSavedDemos();

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submitComparison(repoUrl, question);
  }

  function loadSavedDemo(demo: SavedDemo) {
    loadSavedComparison(demo);
    setRepoUrl(demo.repo_url || "https://github.com/pallets/markupsafe");
    setQuestion(demo.question);
  }

  return (
    <main className="max-w-[1120px] mx-auto px-[1rem] pt-[1.5rem] pb-[3rem] resp-main">
      <RepositoryHero />

      <SavedDemosSection
        savedDemos={savedDemos}
        onSelectDemo={loadSavedDemo}
        loading={loading}
      />

      <RepositoryQuestionForm
        repoUrl={repoUrl}
        question={question}
        onRepoChange={setRepoUrl}
        onQuestionChange={setQuestion}
        onSubmit={handleSubmit}
        loading={loading}
      />

      <ComparisonProgress progress={progress as StreamProgressEvent | null} />

      {error && (
        <p className="rounded-[8px] px-[0.85rem] py-[0.7rem] mb-[0.75rem] font-semibold bg-[#ffebe9] border border-[#ff8182] text-[#82071e]" role="alert">
          {error}
        </p>
      )}

      {result && <ComparisonResult comparison={result} />}

      <HowItWorksSection />
    </main>
  );
}
