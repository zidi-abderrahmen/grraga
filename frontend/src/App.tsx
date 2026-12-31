import { useEffect, useRef, useState } from "react";
import { DEMOS } from "./features/repository-assistant/demoRepositories.js";
import { useComparison } from "./features/repository-assistant/hooks/useComparison.js";
import { useSavedDemos } from "./features/repository-assistant/hooks/useSavedDemos.js";
import { useHowItWorksDialog } from "./features/repository-assistant/hooks/useHowItWorksDialog.js";
import { useQuota } from "./features/repository-assistant/hooks/useQuota.js";
import { TopBar } from "./features/repository-assistant/components/TopBar.js";
import { Composer } from "./features/repository-assistant/components/Composer.js";
import { SavedDemoSuggestions } from "./features/repository-assistant/components/SavedDemoSuggestions.js";
import { ComparisonTurn } from "./features/repository-assistant/components/ComparisonTurn.js";
import { HowItWorksDialog } from "./features/repository-assistant/components/HowItWorksDialog.js";
import { primaryResult } from "./features/repository-assistant/utils/comparisonFormatters.js";
import { fetchActiveModel } from "./features/repository-assistant/services/repositoryApi.js";
import type {
  Comparison,
  SavedDemo,
  StreamProgressEvent,
} from "./features/repository-assistant/types.js";

const DEFAULT_REPO_URL = DEMOS.find((demo) => demo.label === "tawsil-food")?.repoUrl ?? "";
const SAVED_DEMO_FALLBACK_URL = "https://github.com/pallets/markupsafe";

type Turn = {
  id: number;
  question: string;
  repoUrl: string;
  loading: boolean;
  progress: StreamProgressEvent | null;
  error: string;
  result: Comparison | null;
};

function modelFromComparison(comparison: Comparison): string {
  return comparison.model || primaryResult(comparison)?.model || "";
}

export default function App() {
  const [repoUrl, setRepoUrl] = useState(DEFAULT_REPO_URL);
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [validationError, setValidationError] = useState("");
  const [activeModel, setActiveModel] = useState("");
  const nextTurnId = useRef(1);
  const submittingRef = useRef(false);
  const lastTurnRef = useRef<HTMLDivElement>(null);
  const previousTurnCount = useRef(0);

  const { loading, submitComparison } = useComparison();
  const { savedDemos } = useSavedDemos();
  const { quota, refreshQuota } = useQuota();
  const howItWorks = useHowItWorksDialog();

  useEffect(() => {
    let cancelled = false;
    async function loadActiveModel() {
      const info = await fetchActiveModel();
      if (!cancelled && info?.model) {
        setActiveModel((current) => current || info.model);
      }
    }
    loadActiveModel();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (turns.length > previousTurnCount.current) {
      const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      lastTurnRef.current?.scrollIntoView({
        behavior: reduceMotion ? "auto" : "smooth",
        block: "start",
      });
    }
    previousTurnCount.current = turns.length;
  }, [turns.length]);

  function patchTurn(id: number, patch: Partial<Turn>) {
    setTurns((current) =>
      current.map((turn) => (turn.id === id ? { ...turn, ...patch } : turn))
    );
  }

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loading || submittingRef.current) return;
    if (!repoUrl.trim()) {
      setValidationError("Enter a public GitHub repo link, like https://github.com/owner/repo.");
      return;
    }
    if (!question.trim()) {
      setValidationError("Enter a question about the repository.");
      return;
    }

    const submittedQuestion = question.trim();
    const submittedRepoUrl = repoUrl.trim();
    const id = nextTurnId.current++;
    submittingRef.current = true;
    setValidationError("");
    setQuestion("");
    setTurns((current) => [
      ...current,
      {
        id,
        question: submittedQuestion,
        repoUrl: submittedRepoUrl,
        loading: true,
        progress: null,
        error: "",
        result: null,
      },
    ]);

    submitComparison(submittedRepoUrl, submittedQuestion, {
      onProgress: (progress) => patchTurn(id, { progress }),
      onResult: (result) => {
        patchTurn(id, { result, error: "" });
        const model = modelFromComparison(result);
        if (model) setActiveModel(model);
      },
      onError: (message) => patchTurn(id, { error: message }),
      onSettled: () => {
        submittingRef.current = false;
        patchTurn(id, { loading: false, progress: null });
        void refreshQuota();
      },
    });
  }

  function loadSavedDemo(demo: SavedDemo) {
    if (loading || submittingRef.current) return;
    const demoRepoUrl = demo.repo_url || SAVED_DEMO_FALLBACK_URL;
    const id = nextTurnId.current++;
    setRepoUrl(demoRepoUrl);
    setQuestion("");
    setValidationError("");
    setTurns((current) => [
      ...current,
      {
        id,
        question: demo.question,
        repoUrl: demoRepoUrl,
        loading: false,
        progress: null,
        error: "",
        result: demo,
      },
    ]);
    const model = modelFromComparison(demo);
    if (model) setActiveModel(model);
  }

  function startNewComparison() {
    setTurns([]);
    setQuestion("");
    setValidationError("");
    submittingRef.current = false;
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
      activeModel={activeModel}
      quota={quota}
    />
  );

  return (
    <div className="flex min-h-dvh flex-col bg-background font-sans text-fg">
      <TopBar
        helpButtonRef={howItWorks.triggerRef}
        onOpenHelp={howItWorks.open}
        onNewComparison={turns.length > 0 && !loading ? startNewComparison : undefined}
      />

      {turns.length > 0 ? (
        <>
          <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
            <div className="flex flex-col gap-10">
              {turns.map((turn, index) => (
                <div
                  key={turn.id}
                  ref={index === turns.length - 1 ? lastTurnRef : undefined}
                  className="scroll-mt-20"
                >
                  <ComparisonTurn
                    question={turn.question}
                    repoUrl={turn.repoUrl}
                    loading={turn.loading}
                    progress={turn.progress}
                    error={turn.error}
                    result={turn.result}
                  />
                </div>
              ))}
            </div>
          </main>
          <div className="sticky bottom-0 z-10 bg-[linear-gradient(to_top,var(--color-background)_0%,var(--color-background)_78%,transparent_100%)] pt-4 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
            <div className="mx-auto w-full max-w-6xl px-4 sm:px-6">{composer("docked")}</div>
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
