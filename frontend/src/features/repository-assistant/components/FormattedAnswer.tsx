import { useMemo } from "react";
import { CodeBlock } from "./CodeBlock.js";

type AnswerBlock =
  | { type: "text"; text: string }
  | { type: "code"; language: string; code: string };

export function parseAnswerBlocks(answer: string): AnswerBlock[] {
  const lines = answer.replace(/\r\n?/g, "\n").split("\n");
  const blocks: AnswerBlock[] = [];
  let textLines: string[] = [];
  let codeLines: string[] | null = null;
  let language = "";

  function flushText() {
    if (textLines.length === 0) return;
    blocks.push({ type: "text", text: textLines.join("\n") });
    textLines = [];
  }

  for (const line of lines) {
    if (codeLines === null) {
      const fence = line.match(/^\s*```\s*([\w.+#-]+)?\s*$/);
      if (fence) {
        flushText();
        codeLines = [];
        language = fence[1] ?? "";
      } else {
        textLines.push(line);
      }
    } else if (/^\s*```\s*$/.test(line)) {
      blocks.push({ type: "code", language, code: codeLines.join("\n") });
      codeLines = null;
      language = "";
    } else {
      codeLines.push(line);
    }
  }

  if (codeLines !== null) {
    blocks.push({ type: "code", language, code: codeLines.join("\n") });
  }
  flushText();
  return blocks;
}

function renderInline(text: string) {
  return text.split(/(`[^`\n]+`)/g).map((part, index) => {
    if (part.length > 1 && part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={index}
          className="rounded-md border border-border bg-elevated px-1.5 py-0.5 font-mono text-[0.85em] text-fg"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return part;
  });
}

export function FormattedAnswer({ answer }: { answer: string }) {
  const blocks = useMemo(() => parseAnswerBlocks(answer), [answer]);

  return (
    <div className="flex min-w-0 flex-col gap-3 text-[15px] leading-relaxed text-fg">
      {blocks.map((block, index) =>
        block.type === "code" ? (
          <CodeBlock
            key={index}
            code={block.code}
            language={block.language || undefined}
          />
        ) : (
          <p key={index} className="whitespace-pre-wrap break-words">
            {renderInline(block.text)}
          </p>
        )
      )}
    </div>
  );
}
