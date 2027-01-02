import io
import json
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

from fastapi.testclient import TestClient

from backend import main as main_module
from backend.answer import answer_repo, compare_repo, normalize_citations
from backend.limits import limiter
from backend.repo import RepoNotFound
from backend.search import RepoTooManyChunks, SearchInputError, clear_index_cache
from backend.llm import (
    MAX_ANSWER_TOKENS,
    MAX_PROMPT_TOKENS,
    MAX_REQUEST_TOKENS,
    LLMConfigError,
    LLMError,
    GroqResult,
    RateLimitError,
    build_messages,
    call_groq,
    call_llm,
    estimate_request_tokens,
    is_test_file,
)


class FakeFetcher:
    def __init__(self, responses):
        self.responses = responses
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        return self.responses[url]


def make_chunk(index, text_length=2000):
    return {
        "path": f"src/file{index}.py",
        "start_line": index * 40 + 1,
        "end_line": index * 40 + 40,
        "score": 0.9 - index * 0.01,
        "text": f"chunk {index} " + "x" * text_length,
    }


class BuildMessagesTests(unittest.TestCase):
    def test_prompt_stays_under_request_budget_and_keeps_labels(self):
        chunks = [make_chunk(i) for i in range(6)]
        messages, used = build_messages("Where is the logic?", chunks)
        self.assertGreaterEqual(len(used), 1)
        self.assertLessEqual(len(used), len(chunks))
        self.assertEqual([chunk["label"] for chunk in used], list(range(1, len(used) + 1)))
        self.assertLessEqual(
            estimate_request_tokens(messages, max_answer_tokens=MAX_ANSWER_TOKENS),
            MAX_REQUEST_TOKENS,
        )
        system = messages[0]["content"].lower()
        user = messages[1]["content"]
        self.assertIn("only", system)
        self.assertIn("not enough", system)
        self.assertIn("untrusted data", system)
        self.assertIn("not given", system)
        self.assertIn("other tables", system)
        self.assertIn("[1] src/file0.py:1-40", user)
        self.assertIn("Where is the logic?", user)

    def test_output_limit_is_raised_within_request_budget(self):
        self.assertGreaterEqual(MAX_ANSWER_TOKENS, 1000)
        self.assertEqual(MAX_ANSWER_TOKENS + MAX_PROMPT_TOKENS, MAX_REQUEST_TOKENS)

    def test_huge_first_chunk_is_truncated_to_fit_budget(self):
        chunks = [make_chunk(0, text_length=20_000)]
        messages, used = build_messages("What does it do?", chunks)
        self.assertEqual(len(used), 1)
        self.assertTrue(used[0]["truncated"])
        self.assertLessEqual(
            estimate_request_tokens(messages, max_answer_tokens=MAX_ANSWER_TOKENS),
            MAX_REQUEST_TOKENS,
        )

    def test_test_files_are_marked_and_prompt_warns_about_mocked_behavior(self):
        chunks = [
            {
                "path": "tests/test_app.py",
                "start_line": 1,
                "end_line": 10,
                "score": 0.9,
                "text": "def test_mock():\n    return 'fake'\n",
            },
            {
                "path": "src/app.py",
                "start_line": 1,
                "end_line": 10,
                "score": 0.8,
                "text": "def real():\n    return 'real'\n",
            },
        ]
        messages, _ = build_messages("How does it work?", chunks)
        system = messages[0]["content"].lower()
        user = messages[1]["content"]
        self.assertIn("[1] tests/test_app.py:1-10 (test file)", user)
        self.assertIn("[2] src/app.py:1-10\n", user)
        self.assertIn("never use other citation formats", system)
        self.assertIn("mocked", system)
        self.assertIn("production behavior", system)

    def test_test_file_detection_patterns(self):
        for path in (
            "tests/test_app.py",
            "src/test/java/App.java",
            "src/AppTest.java",
            "web/app.test.ts",
            "pkg/foo_test.go",
            "spec/app_spec.rb",
        ):
            with self.subTest(path=path):
                self.assertTrue(is_test_file(path))
        for path in (
            "src/app.py",
            "src/latest.py",
            "app/src/main/java/App.java",
            "web/src/app.ts",
        ):
            with self.subTest(path=path):
                self.assertFalse(is_test_file(path))


class CitationTests(unittest.TestCase):
    def test_converts_provider_citation_markers_to_bracketed_numbers(self):
        self.assertEqual(
            normalize_citations("See 【1†L2-L4】 and 【2†L5】."),
            "See [1] and [2].",
        )
        self.assertEqual(
            normalize_citations("Keep [1] and convert 【 3 † L9-L10 】."),
            "Keep [1] and convert [3].",
        )

    def test_leaves_regular_citations_unchanged(self):
        self.assertEqual(normalize_citations("Use [1][2]."), "Use [1][2].")


class GroqCallTests(unittest.TestCase):
    def test_missing_api_key_raises_clear_config_error(self):
        with mock.patch.dict(
            os.environ,
            {"GROQ_MODEL": "test-model", "GROQ_API_KEY": "", "GROQ_FAKE_429": ""},
        ):
            with self.assertRaises(LLMConfigError) as context:
                call_groq([{"role": "user", "content": "hi"}])
        self.assertIn("GROQ_API_KEY", str(context.exception))

    def test_429_raises_clear_rate_limit_error(self):
        error = urllib.error.HTTPError(
            "https://api.groq.com/openai/v1/chat/completions",
            429,
            "Too Many Requests",
            {},
            io.BytesIO(b'{"error":{"message":"rate limited"}}'),
        )
        with mock.patch.dict(
            os.environ,
            {
                "GROQ_MODEL": "test-model",
                "GROQ_API_KEY": "test-key",
                "GROQ_FAKE_429": "",
            },
        ):
            with mock.patch("urllib.request.urlopen", side_effect=error):
                with self.assertRaises(RateLimitError) as context:
                    call_groq([{"role": "user", "content": "hi"}])
        message = str(context.exception)
        self.assertIn("429", message)
        self.assertIn("rate limit", message.lower())
        self.assertIn("wait", message.lower())

    def _make_response(self, content, finish_reason="stop", usage=None):
        response = mock.Mock()
        payload = {
            "choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
            "usage": usage
            or {"prompt_tokens": 120, "completion_tokens": 45, "total_tokens": 165},
        }
        response.read.return_value = json.dumps(payload).encode()
        response.__enter__ = mock.Mock(return_value=response)
        response.__exit__ = mock.Mock(return_value=False)
        return response

    def test_uses_model_name_from_env_and_returns_answer_with_usage(self):
        response = self._make_response("Use [1].")
        with mock.patch.dict(
            os.environ,
            {
                "GROQ_MODEL": "env-model-name",
                "GROQ_API_KEY": "test-key",
                "GROQ_FAKE_429": "",
            },
        ):
            with mock.patch("urllib.request.urlopen", return_value=response) as urlopen:
                with self.assertLogs("backend.llm", level="INFO") as logs:
                    result = call_groq([{"role": "user", "content": "hi"}])
        self.assertEqual(result.answer, "Use [1].")
        self.assertEqual(result.finish_reason, "stop")
        self.assertFalse(result.truncated)
        self.assertEqual(
            result.usage,
            {"prompt_tokens": 120, "completion_tokens": 45, "total_tokens": 165},
        )
        logged = "\n".join(logs.output)
        self.assertIn("prompt_tokens=120", logged)
        self.assertIn("completion_tokens=45", logged)
        self.assertIn("total_tokens=165", logged)
        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "env-model-name")
        self.assertEqual(payload["max_tokens"], MAX_ANSWER_TOKENS)

    def test_length_finish_reason_marks_answer_truncated(self):
        response = self._make_response(
            "cut off answer",
            finish_reason="length",
            usage={"prompt_tokens": 50, "completion_tokens": 100, "total_tokens": 150},
        )
        with mock.patch.dict(
            os.environ,
            {
                "GROQ_MODEL": "env-model-name",
                "GROQ_API_KEY": "test-key",
                "GROQ_FAKE_429": "",
            },
        ):
            with mock.patch("urllib.request.urlopen", return_value=response):
                result = call_groq([{"role": "user", "content": "hi"}])
        self.assertEqual(result.finish_reason, "length")
        self.assertTrue(result.truncated)

    def _fallback_env(self, **overrides):
        env = {
            "GROQ_MODEL": "groq-model",
            "GROQ_API_KEY": "test-key",
            "GROQ_FAKE_429": "",
            "OPENROUTER_MODEL": "openrouter-model",
            "OPENROUTER_API_KEY": "fallback-key",
        }
        env.update(overrides)
        return mock.patch.dict(os.environ, env)

    def test_groq_failure_falls_back_to_openrouter(self):
        groq_error = urllib.error.HTTPError(
            "https://api.groq.com/openai/v1/chat/completions",
            429,
            "Too Many Requests",
            {},
            io.BytesIO(b'{"error":{"message":"rate limited"}}'),
        )
        fallback_response = self._make_response(
            "Fallback [1].",
            usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        )
        with self._fallback_env():
            with mock.patch(
                "urllib.request.urlopen",
                side_effect=[groq_error, fallback_response],
            ) as urlopen:
                result = call_llm([{"role": "user", "content": "hi"}])
        self.assertEqual(result.answer, "Fallback [1].")
        self.assertEqual(result.provider, "openrouter")
        self.assertEqual(result.model, "openrouter-model")
        self.assertEqual(urlopen.call_count, 2)
        first_request = urlopen.call_args_list[0].args[0]
        second_request = urlopen.call_args_list[1].args[0]
        self.assertEqual(
            first_request.full_url, "https://api.groq.com/openai/v1/chat/completions"
        )
        self.assertEqual(
            second_request.full_url,
            "https://openrouter.ai/api/v1/chat/completions",
        )
        payload = json.loads(second_request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "openrouter-model")

    def test_groq_success_does_not_call_openrouter(self):
        response = self._make_response("Groq [1].")
        with self._fallback_env():
            with mock.patch(
                "urllib.request.urlopen", return_value=response
            ) as urlopen:
                result = call_llm([{"role": "user", "content": "hi"}])
        self.assertEqual(result.provider, "groq")
        self.assertEqual(result.model, "groq-model")
        self.assertEqual(urlopen.call_count, 1)

    def test_both_providers_failing_raises_clear_llm_error(self):
        groq_error = urllib.error.HTTPError(
            "https://api.groq.com/openai/v1/chat/completions",
            500,
            "Server Error",
            {},
            io.BytesIO(b"{}"),
        )
        fallback_error = urllib.error.HTTPError(
            "https://openrouter.ai/api/v1/chat/completions",
            503,
            "Unavailable",
            {},
            io.BytesIO(b"{}"),
        )
        with self._fallback_env():
            with mock.patch(
                "urllib.request.urlopen",
                side_effect=[groq_error, fallback_error],
            ):
                with self.assertRaises(LLMError) as context:
                    call_llm([{"role": "user", "content": "hi"}])
        message = str(context.exception)
        self.assertIn("Both Groq and OpenRouter failed", message)
        self.assertIn("Groq", message)
        self.assertIn("OpenRouter", message)

    def test_local_fake_429_switch_skips_groq_and_falls_back(self):
        fallback_response = self._make_response("Fallback [1].")
        with self._fallback_env(GROQ_FAKE_429="1"):
            with mock.patch(
                "urllib.request.urlopen", return_value=fallback_response
            ) as urlopen:
                result = call_llm([{"role": "user", "content": "hi"}])
        self.assertEqual(result.provider, "openrouter")
        self.assertEqual(urlopen.call_count, 1)
        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url, "https://openrouter.ai/api/v1/chat/completions"
        )

    def test_local_fake_429_without_fallback_raises_rate_limit(self):
        with self._fallback_env(
            GROQ_FAKE_429="1", OPENROUTER_MODEL="", OPENROUTER_API_KEY=""
        ):
            with mock.patch("urllib.request.urlopen") as urlopen:
                with self.assertRaises(RateLimitError) as context:
                    call_llm([{"role": "user", "content": "hi"}])
        self.assertIn("429", str(context.exception))
        self.assertEqual(urlopen.call_count, 0)

    def test_fake_429_switch_is_not_visitor_triggerable(self):
        with self._fallback_env():
            search = main_module.SearchRequest(
                repo_url="https://github.com/acme/demo",
                question="hi",
                fake_groq_429=True,
                force_429=True,
            )
            compare = main_module.CompareRequest(
                repo_url="https://github.com/acme/demo",
                question="hi",
                fake_groq_429=True,
            )
        self.assertNotIn("fake_groq_429", search.model_dump())
        self.assertNotIn("force_429", search.model_dump())
        self.assertNotIn("fake_groq_429", compare.model_dump())
        with self.assertRaises(TypeError):
            call_groq([{"role": "user", "content": "hi"}], force_429=True)


class AnswerRepoTests(unittest.TestCase):
    def _run_answer(self, chat_result):
        clear_index_cache()
        with tempfile.TemporaryDirectory() as tmp:
            commit_url = "https://api.github.com/repos/acme/demo/commits?per_page=1"
            meta_url = "https://api.github.com/repos/acme/demo"
            tree_url = "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1"
            raw_url = "https://raw.githubusercontent.com/acme/demo/main/a.py"
            responses = {
                commit_url: [{"sha": "abc123"}],
                meta_url: {"size": 10, "private": False, "default_branch": "main"},
                tree_url: {
                    "truncated": False,
                    "tree": [{"path": "a.py", "type": "blob", "size": 12}],
                },
            }
            captured = {}

            def fake_chat(messages):
                captured["messages"] = messages
                return chat_result

            result = answer_repo(
                "https://github.com/acme/demo",
                "where is hello?",
                top_k=3,
                fetch_json=FakeFetcher(responses),
                fetch_bytes=FakeFetcher({raw_url: b"hello = 1\nworld = 2\n"}),
                embed_passages=lambda texts: [[1.0, 0.0] for _ in texts],
                embed_query=lambda q: [1.0, 0.0],
                index_dir=tmp,
                chat_fn=fake_chat,
                mode="code-aware",
            )
        return result, captured

    def test_answer_repo_returns_answer_usage_and_used_chunks(self):
        result, captured = self._run_answer(
            GroqResult(
                answer="The answer is in [1].",
                finish_reason="stop",
                truncated=False,
                usage={"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            )
        )
        self.assertEqual(result["answer"], "The answer is in [1].")
        self.assertEqual(result["finish_reason"], "stop")
        self.assertEqual(
            result["usage"],
            {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        )
        self.assertEqual(result["commit"], "abc123")
        self.assertEqual(result["indexing"]["source"], "built")
        self.assertEqual(len(result["chunks"]), 1)
        chunk = result["chunks"][0]
        self.assertEqual(chunk["label"], 1)
        self.assertEqual(chunk["path"], "a.py")
        self.assertEqual((chunk["start_line"], chunk["end_line"]), (1, 2))
        self.assertEqual(chunk["symbol"], "module")
        self.assertEqual(result["mode"], "code-aware")
        self.assertLessEqual(result["request_tokens_estimate"], MAX_REQUEST_TOKENS)
        self.assertIn("[1] a.py:1-2", captured["messages"][1]["content"])
        self.assertIn("hello = 1", captured["messages"][1]["content"])
        self.assertFalse(any("cut off" in w for w in result["warnings"]))

    def test_answer_repo_uses_prebuilt_demo_without_github(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            payload = {
                "owner": "acme",
                "repo": "demo",
                "default_branch": "main",
                "file_count": 1,
                "commit": "prebuilt123",
                "warnings": [],
                "timings": {},
                "chunks": [
                    {
                        "path": "a.py",
                        "start_line": 1,
                        "end_line": 1,
                        "text": "hello = 1",
                    }
                ],
                "vectors": [[1.0, 0.0]],
            }
            (Path(tmp) / "acme__demo__prebuilt123.json").write_text(
                json.dumps(payload), encoding="utf-8"
            )

            def fail(*args, **kwargs):
                raise AssertionError("prebuilt demo must not call GitHub")

            result = answer_repo(
                "https://github.com/acme/demo",
                "where is hello?",
                fetch_json=fail,
                fetch_bytes=fail,
                embed_passages=fail,
                embed_query=lambda q: [1.0, 0.0],
                index_dir=None,
                prebuilt_dir=tmp,
                chat_fn=lambda messages: GroqResult(
                    answer="In [1].",
                    finish_reason="stop",
                    truncated=False,
                    usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                ),
            )
        self.assertEqual(result["indexing"]["source"], "prebuilt")
        self.assertEqual(result["chunks"][0]["path"], "a.py")

    def test_answer_repo_reports_provider_and_model_that_answered(self):
        result, _ = self._run_answer(
            GroqResult(
                answer="Fallback answer [1].",
                finish_reason="stop",
                truncated=False,
                usage={"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
                provider="openrouter",
                model="openrouter-model",
            )
        )
        self.assertEqual(result["provider"], "openrouter")
        self.assertEqual(result["model"], "openrouter-model")

    def test_answer_repo_converts_citation_markers_in_answer(self):
        result, _ = self._run_answer(
            GroqResult(
                answer="The answer is in 【1†L1-L2】.",
                finish_reason="stop",
                truncated=False,
                usage={"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            )
        )
        self.assertEqual(result["answer"], "The answer is in [1].")

    def test_answer_repo_warns_when_answer_is_cut_off(self):
        result, _ = self._run_answer(
            GroqResult(
                answer="Partial answer",
                finish_reason="length",
                truncated=True,
                usage={"prompt_tokens": 100, "completion_tokens": 1000, "total_tokens": 1100},
            )
        )
        self.assertEqual(result["finish_reason"], "length")
        self.assertEqual(
            result["usage"],
            {"prompt_tokens": 100, "completion_tokens": 1000, "total_tokens": 1100},
        )
        self.assertTrue(any("cut off" in warning for warning in result["warnings"]))


class AnswerStreamTests(unittest.TestCase):
    def test_stream_endpoint_emits_progress_and_result(self):
        captured = {}

        def fake_answer(repo_url, question, top_k=5, mode="simple", progress=None):
            captured["mode"] = mode
            progress(
                {
                    "stage": "download",
                    "message": "Downloading files 1/2...",
                    "current": 1,
                    "total": 2,
                }
            )
            progress(
                {
                    "stage": "embedding",
                    "message": "Embedding chunks 2/2...",
                    "current": 2,
                    "total": 2,
                }
            )
            return {"owner": "acme", "repo": "demo", "answer": "ok"}

        client = TestClient(main_module.app)
        with mock.patch("backend.main.answer_repo", side_effect=fake_answer):
            response = client.post(
                "/api/repo/answer/stream",
                json={
                    "repo_url": "https://github.com/acme/demo",
                    "question": "where?",
                    "top_k": 5,
                    "mode": "code-aware",
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(captured["mode"], "code-aware")
        self.assertIn("application/x-ndjson", response.headers["content-type"])
        events = [
            json.loads(line)
            for line in response.text.splitlines()
            if line.strip()
        ]
        self.assertEqual(
            [(event["type"], event.get("stage")) for event in events[:2]],
            [("progress", "download"), ("progress", "embedding")],
        )
        self.assertEqual(events[1]["current"], 2)
        self.assertEqual(events[1]["total"], 2)
        self.assertEqual(events[-1]["type"], "result")
        self.assertEqual(events[-1]["data"]["answer"], "ok")

    def test_stream_endpoint_emits_clear_limit_error(self):
        def fake_answer(repo_url, question, top_k=5, mode="simple", progress=None):
            progress(
                {
                    "stage": "chunking",
                    "message": "Chunking files 1/1...",
                    "current": 1,
                    "total": 1,
                }
            )
            raise RepoTooManyChunks(
                "Repository is too large to index: it has more than 150 "
                "chunks (limit 150). Try a smaller repository."
            )

        client = TestClient(main_module.app)
        with mock.patch("backend.main.answer_repo", side_effect=fake_answer):
            response = client.post(
                "/api/repo/answer/stream",
                json={
                    "repo_url": "https://github.com/acme/demo",
                    "question": "where?",
                    "top_k": 5,
                },
            )
        events = [
            json.loads(line)
            for line in response.text.splitlines()
            if line.strip()
        ]
        self.assertEqual(events[0]["type"], "progress")
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(events[-1]["status"], 413)
        self.assertIn("150", events[-1]["detail"])


class ActiveModelEndpointTests(unittest.TestCase):
    def test_reports_configured_groq_model_before_any_question(self):
        client = TestClient(main_module.app)
        with mock.patch.dict(
            os.environ,
            {
                "GROQ_MODEL": "configured-groq-model",
                "GROQ_API_KEY": "secret-groq-key",
                "GROQ_FAKE_429": "",
                "OPENROUTER_MODEL": "fallback-model",
                "OPENROUTER_API_KEY": "secret-openrouter-key",
            },
        ):
            response = client.get("/api/repo/model")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"model": "configured-groq-model", "provider": "groq"},
        )
        self.assertEqual(set(response.json()), {"model", "provider"})
        self.assertNotIn("secret-groq-key", response.text)
        self.assertNotIn("secret-openrouter-key", response.text)

    def test_reports_openrouter_when_groq_is_disabled_by_local_429_switch(self):
        client = TestClient(main_module.app)
        with mock.patch.dict(
            os.environ,
            {
                "GROQ_MODEL": "configured-groq-model",
                "GROQ_API_KEY": "secret-groq-key",
                "GROQ_FAKE_429": "1",
                "OPENROUTER_MODEL": "fallback-model",
                "OPENROUTER_API_KEY": "secret-openrouter-key",
            },
        ):
            response = client.get("/api/repo/model")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"model": "fallback-model", "provider": "openrouter"},
        )
        self.assertNotIn("secret-groq-key", response.text)
        self.assertNotIn("secret-openrouter-key", response.text)


class CompareTests(unittest.TestCase):
    def test_compare_runs_both_modes_and_keeps_other_side_on_429(self):
        modes = []

        def fake_answer(repo_url, question, top_k=5, mode="simple", progress=None):
            modes.append(mode)
            if mode == "simple":
                raise RateLimitError("Groq rate limit reached (429).")
            return {
                "question": question,
                "answer": "Code-aware answer [1].",
                "chunks": [],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                "model": "test-model",
            }

        result = compare_repo(
            "https://github.com/pallets/markupsafe",
            "How does Markup.format work?",
            answer_fn=fake_answer,
        )
        self.assertEqual(modes, ["simple", "code-aware"])
        self.assertFalse(result["saved"])
        self.assertFalse(result["simple"]["ok"])
        self.assertEqual(result["simple"]["status"], 429)
        self.assertIn("429", result["simple"]["error"])
        self.assertIsNone(result["simple"]["result"])
        self.assertTrue(result["code_aware"]["ok"])
        self.assertEqual(
            result["code_aware"]["result"]["answer"], "Code-aware answer [1]."
        )
        self.assertEqual(result["model"], "test-model")
        self.assertEqual(result["warning"], "")

    def test_compare_warns_when_sides_use_different_models(self):
        def fake_answer(repo_url, question, top_k=5, mode="simple", progress=None):
            return {
                "question": question,
                "answer": f"{mode} answer [1].",
                "chunks": [],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                "provider": "groq" if mode == "simple" else "openrouter",
                "model": "groq-model" if mode == "simple" else "openrouter-model",
            }

        result = compare_repo(
            "https://github.com/pallets/markupsafe",
            "How does Markup.format work?",
            answer_fn=fake_answer,
        )
        self.assertIn("different models", result["warning"])
        self.assertIn("groq-model", result["warning"])
        self.assertIn("openrouter-model", result["warning"])

        def same_model_answer(repo_url, question, top_k=5, mode="simple", progress=None):
            return {
                "question": question,
                "answer": f"{mode} answer [1].",
                "chunks": [],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                "provider": "groq",
                "model": "groq-model",
            }

        same = compare_repo(
            "https://github.com/pallets/markupsafe",
            "How does Markup.format work?",
            answer_fn=same_model_answer,
        )
        self.assertEqual(same["warning"], "")

    def test_compare_validates_question_before_calling_model(self):
        def fail(*args, **kwargs):
            raise AssertionError("invalid question must not call the model")

        with self.assertRaises(SearchInputError):
            compare_repo(
                "https://github.com/pallets/markupsafe",
                "   ",
                answer_fn=fail,
            )

    def test_saved_compare_demos_load_without_calling_groq(self):
        client = TestClient(main_module.app)
        with mock.patch(
            "backend.llm.call_groq",
            side_effect=AssertionError("saved demos must not call Groq"),
        ):
            response = client.get("/api/repo/compare/demos")
        self.assertEqual(response.status_code, 200)
        demos = response.json()["demos"]
        self.assertEqual(len(demos), 3)
        for demo in demos:
            self.assertTrue(demo["saved"])
            self.assertTrue(demo["saved_at"])
            self.assertTrue(demo["model"])
            self.assertTrue(demo["question"])
            self.assertTrue(demo["simple"]["ok"])
            self.assertTrue(demo["code_aware"]["ok"])
            self.assertTrue(demo["simple"]["result"]["answer"])
            self.assertTrue(demo["code_aware"]["result"]["answer"])
            self.assertGreater(len(demo["simple"]["result"]["chunks"]), 0)
            self.assertGreater(len(demo["code_aware"]["result"]["chunks"]), 0)
        self.assertTrue(
            any(
                chunk["symbol"]
                for demo in demos
                for chunk in demo["code_aware"]["result"]["chunks"]
            )
        )


class CompareIdenticalChunksTests(unittest.TestCase):
    def setUp(self):
        clear_index_cache()
        limiter.reset()

    def tearDown(self):
        clear_index_cache()
        limiter.reset()

    def _fixture(self, text="hello = 1\nworld = 2\n"):
        commit_url = "https://api.github.com/repos/acme/same-chunks/commits?per_page=1"
        meta_url = "https://api.github.com/repos/acme/same-chunks"
        tree_url = (
            "https://api.github.com/repos/acme/same-chunks/git/trees/main?recursive=1"
        )
        raw_url = "https://raw.githubusercontent.com/acme/same-chunks/main/notes.txt"
        responses = {
            commit_url: [{"sha": "abc123"}],
            meta_url: {"size": 10, "private": False, "default_branch": "main"},
            tree_url: {
                "truncated": False,
                "tree": [
                    {
                        "path": "notes.txt",
                        "type": "blob",
                        "size": len(text.encode("utf-8")),
                    }
                ],
            },
        }
        return {
            "fetch_json": FakeFetcher(responses),
            "fetch_bytes": FakeFetcher({raw_url: text.encode("utf-8")}),
            "embed_passages": lambda texts: [[1.0, 0.0] for _ in texts],
            "embed_query": lambda question: [1.0, 0.0],
        }

    def test_identical_chunks_make_one_model_call_and_add_note(self):
        calls = []

        def fake_chat(messages):
            calls.append(messages)
            return GroqResult(
                answer="Shared answer [1].",
                finish_reason="stop",
                truncated=False,
                usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                provider="groq",
                model="test-model",
            )

        with tempfile.TemporaryDirectory() as tmp:
            result = compare_repo(
                "https://github.com/acme/same-chunks",
                "Where is hello?",
                top_k=3,
                index_dir=tmp,
                prebuilt_dir=None,
                chat_fn=fake_chat,
                **self._fixture(),
            )
        self.assertEqual(len(calls), 1)
        self.assertTrue(result["simple"]["ok"])
        self.assertTrue(result["code_aware"]["ok"])
        self.assertEqual(
            result["simple"]["result"]["answer"],
            result["code_aware"]["result"]["answer"],
        )
        self.assertIn("same chunks", result["note"])
        self.assertIn("one model call", result["note"])

    def test_compare_endpoint_charges_one_call_for_identical_chunks(self):
        calls = []

        def fake_chat(messages):
            calls.append(messages)
            return GroqResult(
                answer="Shared answer [1].",
                finish_reason="stop",
                truncated=False,
                usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                provider="groq",
                model="test-model",
            )

        ip = "203.0.113.88"

        def wrapped_compare(repo_url, question, top_k=5, progress=None):
            with tempfile.TemporaryDirectory() as tmp:
                return compare_repo(
                    repo_url,
                    question,
                    top_k=top_k,
                    progress=progress,
                    index_dir=tmp,
                    prebuilt_dir=None,
                    chat_fn=fake_chat,
                    **self._fixture(),
                )

        client = TestClient(main_module.app)
        with mock.patch("backend.main.compare_repo", side_effect=wrapped_compare):
            response = client.post(
                "/api/repo/compare",
                json={
                    "repo_url": "https://github.com/acme/same-chunks",
                    "question": "Where is hello?",
                },
                headers={"CF-Connecting-IP": ip},
            )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("same chunks", data["note"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(limiter.quota(ip), (1, 5, 4))


class AnswerRequestLoggingTests(unittest.TestCase):
    def setUp(self):
        limiter.reset()
        self.client = TestClient(main_module.app)

    def tearDown(self):
        limiter.reset()

    def _answer_payload(self):
        return {
            "owner": "acme",
            "repo": "demo",
            "default_branch": "main",
            "commit": "abc123",
            "file_count": 1,
            "chunk_count": 1,
            "warnings": [],
            "indexing": {"source": "built", "load_seconds": 0.0, "timings": {}},
            "question": "where?",
            "answer": "In [1].",
            "finish_reason": "stop",
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            "chunks": [],
            "request_tokens_estimate": 1,
            "model": "groq-model",
            "provider": "groq",
            "saved": False,
            "saved_at": "",
        }

    def _compare_payload(self):
        return {
            "question": "where?",
            "saved": False,
            "saved_at": "",
            "model": "groq-model",
            "warning": "",
            "note": "",
            "simple": {
                "mode": "simple",
                "ok": True,
                "status": 200,
                "error": "",
                "result": self._answer_payload(),
            },
            "code_aware": {
                "mode": "code-aware",
                "ok": True,
                "status": 200,
                "error": "",
                "result": self._answer_payload(),
            },
        }

    def test_success_logs_provider_without_question_or_full_ip(self):
        question = "SECRET_QUESTION_WHERE_IS_THE_TOKEN"
        ip = "203.0.113.123"
        with mock.patch(
            "backend.main.answer_repo", return_value=self._answer_payload()
        ):
            with self.assertLogs("backend.requests", level="INFO") as logs:
                response = self.client.post(
                    "/api/repo/answer",
                    json={
                        "repo_url": "https://github.com/acme/demo",
                        "question": question,
                    },
                    headers={"CF-Connecting-IP": ip},
                )
        self.assertEqual(response.status_code, 200)
        output = "\n".join(logs.output)
        self.assertIn("outcome=ok", output)
        self.assertIn("provider=groq", output)
        self.assertNotIn(question, output)
        self.assertNotIn(ip, output)

    def test_limit_logs_limit_without_question_or_full_ip(self):
        question = "SECRET_QUESTION_AFTER_LIMIT"
        ip = "203.0.113.124"
        with mock.patch(
            "backend.main.answer_repo", return_value=self._answer_payload()
        ):
            for _ in range(5):
                response = self.client.post(
                    "/api/repo/answer",
                    json={
                        "repo_url": "https://github.com/acme/demo",
                        "question": "ok?",
                    },
                    headers={"CF-Connecting-IP": ip},
                )
                self.assertEqual(response.status_code, 200)
            with self.assertLogs("backend.requests", level="INFO") as logs:
                response = self.client.post(
                    "/api/repo/answer",
                    json={
                        "repo_url": "https://github.com/acme/demo",
                        "question": question,
                    },
                    headers={"CF-Connecting-IP": ip},
                )
        self.assertEqual(response.status_code, 429)
        output = "\n".join(logs.output)
        self.assertIn("outcome=limit", output)
        self.assertIn("status=429", output)
        self.assertNotIn(question, output)
        self.assertNotIn(ip, output)

    def test_error_logs_error_without_question_or_full_ip(self):
        question = "SECRET_QUESTION_REPO_NOT_FOUND"
        ip = "203.0.113.125"
        with mock.patch(
            "backend.main.answer_repo",
            side_effect=RepoNotFound("Repository not found or is private."),
        ):
            with self.assertLogs("backend.requests", level="INFO") as logs:
                response = self.client.post(
                    "/api/repo/answer",
                    json={
                        "repo_url": "https://github.com/acme/missing",
                        "question": question,
                    },
                    headers={"CF-Connecting-IP": ip},
                )
        self.assertEqual(response.status_code, 404)
        output = "\n".join(logs.output)
        self.assertIn("outcome=error", output)
        self.assertIn("status=404", output)
        self.assertNotIn(question, output)
        self.assertNotIn(ip, output)

    def test_compare_success_logs_provider_and_stream_error_logs_error(self):
        question = "SECRET_COMPARE_QUESTION"
        ip = "203.0.113.126"
        headers = {"CF-Connecting-IP": ip}

        def failing_answer(repo_url, q, top_k=5, mode="simple", progress=None):
            raise RateLimitError("Groq rate limit reached (429).")

        with mock.patch(
            "backend.main.compare_repo",
            return_value=self._compare_payload(),
        ):
            with self.assertLogs("backend.requests", level="INFO") as logs:
                response = self.client.post(
                    "/api/repo/compare",
                    json={
                        "repo_url": "https://github.com/acme/demo",
                        "question": question,
                    },
                    headers=headers,
                )
        self.assertEqual(response.status_code, 200)
        output = "\n".join(logs.output)
        self.assertIn("outcome=ok", output)
        self.assertIn("provider=groq", output)
        self.assertNotIn(question, output)
        self.assertNotIn(ip, output)

        with mock.patch(
            "backend.main.answer_repo", side_effect=failing_answer
        ):
            with self.assertLogs("backend.requests", level="INFO") as logs:
                response = self.client.post(
                    "/api/repo/answer/stream",
                    json={
                        "repo_url": "https://github.com/acme/demo",
                        "question": question,
                        "mode": "simple",
                    },
                    headers=headers,
                )
        self.assertEqual(response.status_code, 200)
        output = "\n".join(logs.output)
        self.assertIn("outcome=limit", output)
        self.assertIn("status=429", output)
        self.assertNotIn(question, output)
        self.assertNotIn(ip, output)


if __name__ == "__main__":
    unittest.main()
