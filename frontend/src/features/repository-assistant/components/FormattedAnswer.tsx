import { MarkdownContent } from "./MarkdownContent.js";

const CITATION_MARKER_RE = /【\s*(\d+)\s*†[^】]*】/g;

export function normalizeCitations(answer: string): string {
  return answer.replace(CITATION_MARKER_RE, "[$1]");
}

export function FormattedAnswer({ answer }: { answer: string }) {
  return <MarkdownContent markdown={normalizeCitations(answer)} />;
}
