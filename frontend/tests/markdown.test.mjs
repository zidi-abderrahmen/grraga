import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { after, before, test } from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const root = fileURLToPath(new URL("../", import.meta.url));
let server;
let MarkdownContent;
let FormattedAnswer;
let AnswerPanel;

before(async () => {
  server = await createServer({
    root,
    logLevel: "silent",
    appType: "custom",
    server: { middlewareMode: true },
  });
  ({ MarkdownContent } = await server.ssrLoadModule(
    "/src/features/repository-assistant/components/MarkdownContent.tsx"
  ));
  ({ FormattedAnswer } = await server.ssrLoadModule(
    "/src/features/repository-assistant/components/FormattedAnswer.tsx"
  ));
  ({ AnswerPanel } = await server.ssrLoadModule(
    "/src/features/repository-assistant/components/AnswerPanel.tsx"
  ));
});

after(async () => {
  if (server) await server.close();
});

test("renders full GFM markdown including tables, quotes, links, and code", () => {
  const markdown = [
    "# Title",
    "",
    "- one",
    "- two",
    "",
    "| A | B |",
    "| --- | --- |",
    "| 1 | 2 |",
    "",
    "> quoted",
    "",
    "[site](https://example.com)",
    "",
    "```js",
    "const x = 1;",
    "```",
  ].join("\n");
  const html = renderToStaticMarkup(
    React.createElement(MarkdownContent, { markdown })
  );
  assert.match(html, /<h1>Title<\/h1>/);
  assert.match(html, /<ul>/);
  assert.match(html, /<table>/);
  assert.match(html, /<blockquote>/);
  assert.match(html, /href="https:\/\/example.com"/);
  assert.match(html, /const x = 1;/);
  assert.match(html, /Copy code/);
});

test("does not render raw HTML or remote images", () => {
  const markdown = [
    "<script>alert('x')</script>",
    "",
    "<img src=\"https://remote.test/raw.png\" alt=\"raw\">",
    "",
    "![Alt text](https://remote.test/image.png)",
  ].join("\n");
  const html = renderToStaticMarkup(
    React.createElement(MarkdownContent, { markdown })
  );
  assert.doesNotMatch(html, /<script/i);
  assert.doesNotMatch(html, /<img/i);
  assert.doesNotMatch(html, /remote\.test/);
  assert.match(html, /\[image omitted: Alt text\]/);
});

test("formatted answers normalize provider citation markers", () => {
  const html = renderToStaticMarkup(
    React.createElement(FormattedAnswer, {
      answer: "See 【1†L2-L3】 and **details**.",
    })
  );
  assert.match(html, /See \[1\] and <strong>details<\/strong>\./);
  assert.doesNotMatch(html, /【/);
});

test("answers include a copy Markdown button", () => {
  const side = {
    ok: true,
    mode: "simple",
    result: {
      owner: "acme",
      repo: "demo",
      file_count: 1,
      chunk_count: 1,
      default_branch: "main",
      indexing: null,
      commit: "abc123",
      model: "test-model",
      provider: "groq",
      answer: "## Answer\n\n- **point** [1]",
      warnings: [],
      usage: null,
      finish_reason: "stop",
      request_tokens_estimate: 10,
      chunks: [],
    },
  };
  const strategy = {
    key: "simple",
    title: "Simple",
    summary: "fixed chunks",
    dotClass: "",
    textClass: "",
  };
  const html = renderToStaticMarkup(
    React.createElement(AnswerPanel, { strategy, side })
  );
  assert.match(html, /aria-label="Copy answer Markdown"/);
  assert.match(html, /<h2>Answer<\/h2>/);
  assert.match(html, /<strong>point<\/strong>/);
});

test("answer footer keeps copy beside tokens and hides input/output in info tooltip", () => {
  const side = {
    ok: true,
    mode: "simple",
    result: {
      owner: "acme",
      repo: "demo",
      file_count: 1,
      chunk_count: 1,
      default_branch: "main",
      indexing: null,
      commit: "abc123",
      model: "test-model",
      provider: "groq",
      answer: "## Answer\n\nBody [1]",
      warnings: [],
      usage: { prompt_tokens: 1200, completion_tokens: 345, total_tokens: 1545 },
      finish_reason: "stop",
      request_tokens_estimate: 1300,
      chunks: [],
    },
  };
  const strategy = {
    key: "simple",
    title: "Simple",
    summary: "fixed chunks",
    dotClass: "",
    textClass: "",
  };
  const html = renderToStaticMarkup(
    React.createElement(AnswerPanel, { strategy, side })
  );
  const answerIndex = html.indexOf("<h2>Answer</h2>");
  const footerIndex = html.indexOf("<footer");
  const copyIndex = html.indexOf('aria-label="Copy answer Markdown"');
  const tokensIndex = html.indexOf("1,545 tokens");
  const infoIndex = html.indexOf('aria-label="Token usage details"');
  assert.ok(answerIndex >= 0 && footerIndex > answerIndex);
  assert.ok(copyIndex > footerIndex);
  assert.ok(tokensIndex > copyIndex);
  assert.ok(infoIndex > tokensIndex);
  assert.match(html, /role="tooltip"/);
  assert.match(html, /Input tokens<\/span><span[^>]*>1,200<\/span>/);
  assert.match(html, /Output tokens<\/span><span[^>]*>345<\/span>/);
  assert.match(html, /Finish reason<\/span><span[^>]*>stop<\/span>/);
  assert.doesNotMatch(html, /1,545 tokens \([^)]*prompt/);
});
