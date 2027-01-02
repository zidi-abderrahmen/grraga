import { isValidElement, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { CodeBlock } from "./CodeBlock.js";

const REMARK_PLUGINS = [remarkGfm];

function textFromChildren(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") {
    return String(node);
  }
  if (Array.isArray(node)) {
    return node.map(textFromChildren).join("");
  }
  return "";
}

const MARKDOWN_COMPONENTS: Components = {
  pre({ children }) {
    const child = Array.isArray(children) ? children[0] : children;
    if (!isValidElement(child)) {
      return (
        <pre className="overflow-x-auto rounded-xl border border-border bg-surface p-3 font-mono text-xs text-fg-2">
          {children}
        </pre>
      );
    }
    const props = child.props as { className?: string; children?: ReactNode };
    const className = props.className ?? "";
    const language = /(?:^|\s)language-([^\s]+)/.exec(className)?.[1];
    const code = textFromChildren(props.children).replace(/\n$/, "");
    return <CodeBlock code={code} language={language} className="my-1" />;
  },
  code({ className, children, node: _node, ...props }) {
    return (
      <code
        className={`rounded-md border border-border bg-elevated px-1.5 py-0.5 font-mono text-[0.85em] text-fg ${className ?? ""}`}
        {...props}
      >
        {children}
      </code>
    );
  },
  a({ href, children, node: _node, ...props }) {
    const external = typeof href === "string" && /^https?:\/\//i.test(href);
    return (
      <a
        href={href}
        {...props}
        target={external ? "_blank" : undefined}
        rel={external ? "noopener noreferrer" : undefined}
      >
        {children}
      </a>
    );
  },
  img({ alt }) {
    return (
      <span className="rounded border border-border bg-raised px-1.5 py-0.5 text-xs text-muted">
        [image omitted{alt ? `: ${alt}` : ""}]
      </span>
    );
  },
  table({ children, node: _node, ...props }) {
    return (
      <div className="my-1 overflow-x-auto">
        <table {...props}>{children}</table>
      </div>
    );
  },
};

type Props = {
  markdown: string;
  className?: string;
};

export function MarkdownContent({ markdown, className = "" }: Props) {
  return (
    <div className={`markdown-body min-w-0 ${className}`}>
      <ReactMarkdown
        remarkPlugins={REMARK_PLUGINS}
        components={MARKDOWN_COMPONENTS}
        skipHtml
      >
        {markdown}
      </ReactMarkdown>
    </div>
  );
}
