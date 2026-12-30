import { useState } from "react";
import { useComparison } from "./features/repository-assistant/hooks/useComparison.js";
import { useSavedDemos } from "./features/repository-assistant/hooks/useSavedDemos.js";
import { RepositoryHero } from "./features/repository-assistant/components/RepositoryHero.jsx";
import { SavedDemosSection } from "./features/repository-assistant/components/SavedDemosSection.jsx";
import { RepositoryQuestionForm } from "./features/repository-assistant/components/RepositoryQuestionForm.jsx";
import { ComparisonProgress } from "./features/repository-assistant/components/ComparisonProgress.jsx";
import { ComparisonResult } from "./features/repository-assistant/components/ComparisonResult.jsx";
import { HowItWorksSection } from "./features/repository-assistant/components/HowItWorksSection.jsx";

export default function App() {
  const [repoUrl, setRepoUrl] = useState("");
  const [question, setQuestion] = useState("");

  const { result, error, loading, progress, submitComparison, loadSavedComparison } =
    useComparison();

  const { savedDemos } = useSavedDemos();

  function handleSubmit(event) {
    event.preventDefault();
    submitComparison(repoUrl, question);
  }

  function loadSavedDemo(demo) {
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

      <ComparisonProgress progress={progress} />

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
