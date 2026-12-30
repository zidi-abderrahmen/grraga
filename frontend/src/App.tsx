import { useState } from "react";
import { DEMOS } from "./features/repository-assistant/demoRepositories.js";
import { useComparison } from "./features/repository-assistant/hooks/useComparison.js";
import { useSavedDemos } from "./features/repository-assistant/hooks/useSavedDemos.js";
import { useHowItWorksDialog } from "./features/repository-assistant/hooks/useHowItWorksDialog.js";
import { TopBar } from "./features/repository-assistant/components/TopBar.js";
import { Composer } from "./features/repository-assistant/components/Composer.js";
import { SavedDemoSuggestions } from "./features/repository-assistant/components/SavedDemoSuggestions.js";
import { ComparisonTurn } from "./features/repository-assistant/components/ComparisonTurn.js";
import { HowItWorksDialog } from "./features/repository-assistant/components/HowItWorksDialog.js";
import type { SavedDemo, StreamProgressEvent } from "./features/repository-assistant/types.js";

const DEFAULT_REPO_URL = DEMOS.find((demo) => demo.label === "tawsil-food")?.repoUrl ?? "";
const SAVED_DEMO_FALLBACK_URL = "https://github.com/pallets/markupsafe";

type Turn = { question: string; repoUrl: string };

export default function App() {
  const [repoUrl, setRepoUrl] = useState(DEFAULT_REPO_URL);
  const [question, setQuestion] = useState("");
  const [turn, setTurn] = useState<Turn | null>(null);
  const [validationError, setValidationError] = useState("");

  const { result, error, loading, progress, submitComparison, loadSavedComparison } =
    useComparison();
  const { savedDemos } = useSavedDemos();
  const howItWorks = useHowItWorksDialog();

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loading) return;
    if (!repoUrl.trim()) {
      setValidationError("Enter a public GitHub repo link, like https://github.com/owner/repo.");
      return;
    }
    if (!question.trim()) {
      setValidationError("Enter a question about the repository.");
      return;
    }
    setValidationError("");
    setTurn({ question: question.trim(), repoUrl });
    window.scrollTo({ top: 0 });
    submitComparison(repoUrl, question);
  }

  function loadSavedDemo(demo: SavedDemo) {
    const demoRepoUrl = demo.repo_url || SAVED_DEMO_FALLBACK_URL;
    loadSavedComparison(demo);
    setRepoUrl(demoRepoUrl);
    setQuestion(demo.question);
    setValidationError("");
    setTurn({ question: demo.question, repoUrl: demoRepoUrl });
    window.scrollTo({ top: 0 });
  }

  function startNewComparison() {
    setTurn(null);
    setQuestion("");
    setValidationError("");
  }

  const composer = (variant: "hero" | "docked") => (
    <Composer
      repoUrl={repoUrl}
      question={question}
      onRepoChange={setRepoUrl}
      onQuestionChange={(value) => {
        setQuestion(value);
        if (validationError) setValidationError("");
      }}
      onSubmit={handleSubmit}
      loading={loading}
      validationError={validationError}
      variant={variant}
    />
  );

  return (
    <div className="flex min-h-dvh flex-col bg-background font-sans text-fg">
      <TopBar
        helpButtonRef={howItWorks.triggerRef}
        onOpenHelp={howItWorks.open}
        onNewComparison={turn && !loading ? startNewComparison : undefined}
      />

      {turn ? (
        <>
          <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
            <ComparisonTurn
              question={turn.question}
              repoUrl={turn.repoUrl}
              loading={loading}
              progress={progress as StreamProgressEvent | null}
              error={error}
              result={result}
            />
          </main>
          <div className="sticky bottom-0 z-10 border-t border-border bg-background/90 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur sm:px-6">
            <div className="mx-auto w-full max-w-3xl">{composer("docked")}</div>
          </div>
        </>
      ) : (
        <main className="flex flex-1 flex-col items-center justify-center px-4 py-10 sm:px-6">
          <div className="flex w-full max-w-3xl flex-col gap-8">
            <div className="flex flex-col gap-3 text-center">
              <h1 className="text-balance text-3xl font-semibold tracking-tight sm:text-4xl">
                Ask a repository a question
              </h1>
              <p className="mx-auto max-w-xl text-pretty leading-relaxed text-fg-2">
                Get two answers side by side, one from{" "}
                <span className="text-simple">Simple</span> line chunks and one from{" "}
                <span className="text-code">Code-aware</span> function chunks, each citing the
                exact source lines.
              </p>
            </div>
            {composer("hero")}
            <SavedDemoSuggestions
              savedDemos={savedDemos}
              onSelectDemo={loadSavedDemo}
              loading={loading}
            />
          </div>
        </main>
      )}

      <HowItWorksDialog
        dialogRef={howItWorks.dialogRef}
        onClose={howItWorks.close}
        onClosed={howItWorks.handleClosed}
      />
    </div>
  );
}
