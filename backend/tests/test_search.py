import gzip
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from backend.chunking import (
    MAX_CHUNKS,
    MAX_FILE_SIZE_BYTES,
    Chunk,
    chunk_text,
    chunk_text_code_aware,
    is_text_file,
)
from backend.search import (
    MAX_QUESTION_LENGTH,
    RepoIndex,
    RepoTooManyChunks,
    SearchInputError,
    build_index,
    clear_index_cache,
    cosine_similarity,
    fetch_text_files,
    get_index,
    search_index,
    search_repo,
)


class FakeFetcher:
    def __init__(self, responses):
        self.responses = responses
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        if url not in self.responses:
            raise AssertionError(f"Unexpected URL: {url}")
        return self.responses[url]


class ChunkingTests(unittest.TestCase):
    def test_fixed_size_line_chunks_keep_line_numbers(self):
        text = "\n".join(f"line {number}" for number in range(1, 86))
        chunks = chunk_text("app.py", text)
        self.assertEqual(
            [(c.path, c.start_line, c.end_line) for c in chunks],
            [("app.py", 1, 40), ("app.py", 41, 80), ("app.py", 81, 85)],
        )
        self.assertTrue(chunks[0].text.startswith("line 1\n"))
        self.assertEqual(chunks[1].text.splitlines()[0], "line 41")
        self.assertEqual(chunks[2].text.splitlines()[-1], "line 85")

    def test_empty_and_blank_files_make_no_chunks(self):
        self.assertEqual(chunk_text("x.py", ""), [])
        self.assertEqual(chunk_text("x.py", "\n  \n"), [])

    def test_max_chunks_limit(self):
        text = "\n".join(f"line {number}" for number in range(1, 200))
        self.assertEqual(len(chunk_text("x.py", text, max_chunks=2)), 2)
        self.assertEqual(chunk_text("x.py", text, max_chunks=0), [])

    def test_text_file_limits(self):
        self.assertTrue(is_text_file("src/app.py", 100))
        self.assertTrue(is_text_file("migrations/001_init.sql", 100))
        self.assertTrue(is_text_file("SCHEMA.SQL", 100))
        self.assertTrue(is_text_file("docs/source/CAHIER_DES_CHARGES.md", 151570))
        self.assertFalse(is_text_file("logo.png", 100))
        self.assertFalse(is_text_file("empty.py", 0))
        self.assertFalse(is_text_file("big.py", MAX_FILE_SIZE_BYTES + 1))


class CodeAwareChunkingTests(unittest.TestCase):
    def test_keeps_functions_classes_imports_and_module_code(self):
        source = (
            "import os\n"
            "\n"
            "VALUE = 1\n"
            "\n"
            "def add(a, b):\n"
            "    return a + b\n"
            "\n"
            "class Small:\n"
            "    def method(self):\n"
            "        return os.name\n"
        )
        chunks = chunk_text_code_aware("app.py", source)
        symbols = [chunk.symbol for chunk in chunks]
        self.assertIn("module", symbols)
        self.assertIn("add", symbols)
        self.assertIn("Small", symbols)

        module = next(chunk for chunk in chunks if chunk.symbol == "module")
        self.assertIn("import os", module.text)
        self.assertIn("VALUE = 1", module.text)

        add = next(chunk for chunk in chunks if chunk.symbol == "add")
        self.assertEqual((add.start_line, add.end_line), (5, 6))
        self.assertIn("def add(a, b):", add.text)
        self.assertIn("return a + b", add.text)

        small = next(chunk for chunk in chunks if chunk.symbol == "Small")
        self.assertIn("class Small:", small.text)
        self.assertIn("def method(self):", small.text)

    def test_large_class_splits_by_method_and_keeps_class_header(self):
        source = (
            "class Big:\n"
            "    value = 1\n"
            "    def first(self):\n"
            "        return 1\n"
            "    def second(self):\n"
            "        return 2\n"
        )
        chunks = chunk_text_code_aware("big.py", source, max_chars=60)
        symbols = [chunk.symbol for chunk in chunks]
        self.assertIn("Big", symbols)
        self.assertIn("Big.first", symbols)
        self.assertIn("Big.second", symbols)
        header = next(chunk for chunk in chunks if chunk.symbol == "Big")
        self.assertIn("class Big:", header.text)
        self.assertNotIn("def first", header.text)
        first = next(chunk for chunk in chunks if chunk.symbol == "Big.first")
        self.assertIn("def first(self):", first.text)
        self.assertNotIn("def second", first.text)
        second = next(chunk for chunk in chunks if chunk.symbol == "Big.second")
        self.assertIn("def second(self):", second.text)
        self.assertTrue(all(len(chunk.text) <= 60 for chunk in chunks))

    def test_merges_neighbouring_small_chunks_in_same_scope_only(self):
        source = (
            "def first():\n"
            "    return 1\n"
            "\n"
            "def second():\n"
            "    return 2\n"
            "\n"
            "class Kept:\n"
            "    pass\n"
            "\n"
            "def third():\n"
            "    return 3\n"
        )
        chunks = chunk_text_code_aware("small.py", source, max_chars=1200)
        self.assertEqual([chunk.symbol for chunk in chunks], ["first, second", "Kept", "third"])
        merged = chunks[0]
        self.assertEqual((merged.start_line, merged.end_line), (1, 5))
        self.assertIn("def first():", merged.text)
        self.assertIn("def second():", merged.text)
        self.assertEqual(merged.text, "\n".join(source.splitlines()[0:5]))

    def test_merges_small_methods_of_same_class_and_keeps_names(self):
        source = (
            "class Tiny:\n"
            "    def a(self):\n"
            "        return 1\n"
            "    def b(self):\n"
            "        return 2\n"
            "    def c(self):\n"
            "        return 3\n"
            "    def d(self):\n"
            "        return 4\n"
            "    def e(self):\n"
            "        return 5\n"
            "\n"
            "def outside():\n"
            "    return 6\n"
        )
        chunks = chunk_text_code_aware("tiny.py", source, max_chars=130)
        self.assertEqual(
            [chunk.symbol for chunk in chunks],
            ["Tiny", "Tiny.a, Tiny.b, Tiny.c", "Tiny.d, Tiny.e", "outside"],
        )
        self.assertEqual((chunks[0].start_line, chunks[0].end_line), (1, 1))
        self.assertEqual((chunks[1].start_line, chunks[1].end_line), (2, 7))
        self.assertEqual((chunks[2].start_line, chunks[2].end_line), (8, 11))
        self.assertEqual((chunks[3].start_line, chunks[3].end_line), (13, 14))

    def test_oversized_function_is_split_safely(self):
        lines = ["def huge():"]
        lines.extend(f"    value_{number} = {number}" for number in range(120))
        source = "\n".join(lines)
        chunks = chunk_text_code_aware("huge.py", source, max_chars=300)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk.symbol == "huge" for chunk in chunks))
        self.assertTrue(all(len(chunk.text) <= 300 for chunk in chunks))
        self.assertEqual(chunks[0].start_line, 1)
        self.assertEqual(chunks[-1].end_line, len(lines))
        combined = "\n".join(chunk.text for chunk in chunks)
        self.assertEqual(combined, source)

    def test_oversized_single_line_is_split_safely(self):
        source = "def f():\n    x = '" + "a" * 700 + "'\n"
        chunks = chunk_text_code_aware("long.py", source, max_chars=300)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk.symbol == "f" for chunk in chunks))
        self.assertTrue(all(len(chunk.text) <= 300 for chunk in chunks))

    def test_parse_errors_and_other_languages_fall_back_to_simple(self):
        bad_python = "def broken(:\n    pass\n"
        self.assertEqual(
            chunk_text_code_aware("bad.py", bad_python),
            chunk_text("bad.py", bad_python),
        )
        js_source = "\n".join(f"const value{index} = {index};" for index in range(100))
        self.assertEqual(
            chunk_text_code_aware("app.js", js_source),
            chunk_text("app.js", js_source),
        )

    def test_java_keeps_whole_methods_with_annotations_and_javadoc(self):
        source = (
            "package com.example;\n"
            "\n"
            "import java.util.List;\n"
            "\n"
            "/** Class documentation. */\n"
            "@Deprecated\n"
            "public class Big {\n"
            "    private int value;\n"
            "\n"
            "    /** First method documentation. */\n"
            "    @Override\n"
            "    @SuppressWarnings(\"unchecked\")\n"
            "    public int first(String name) throws Exception {\n"
            "        return value + name.length();\n"
            "    }\n"
            "\n"
            "    /** Second method documentation. */\n"
            "    public void second() {\n"
            "        System.out.println(value);\n"
            "    }\n"
            "}\n"
        )
        chunks = chunk_text_code_aware("Big.java", source, max_chars=230)
        symbols = [chunk.symbol for chunk in chunks]
        self.assertIn("module", symbols)
        self.assertIn("Big", symbols)
        self.assertIn("Big.first", symbols)
        self.assertIn("Big.second", symbols)
        self.assertTrue(all(len(chunk.text) <= 230 for chunk in chunks))

        first = next(chunk for chunk in chunks if chunk.symbol == "Big.first")
        self.assertIn("/** First method documentation. */", first.text)
        self.assertIn("@Override", first.text)
        self.assertIn("@SuppressWarnings(\"unchecked\")", first.text)
        self.assertIn("public int first(String name)", first.text)
        self.assertIn("return value + name.length();", first.text)
        self.assertNotIn("second()", first.text)

        second = next(chunk for chunk in chunks if chunk.symbol == "Big.second")
        self.assertIn("/** Second method documentation. */", second.text)
        self.assertIn("public void second()", second.text)
        self.assertNotIn("first(", second.text)

        class_header = next(
            chunk
            for chunk in chunks
            if chunk.symbol == "Big" and "class Big" in chunk.text
        )
        self.assertIn("/** Class documentation. */", class_header.text)
        self.assertIn("@Deprecated", class_header.text)

    def test_large_java_class_splits_by_method_with_class_symbol(self):
        source = (
            "public class Large {\n"
            "    private int total;\n"
            "    public int add(int value) {\n"
            "        total += value;\n"
            "        return total;\n"
            "    }\n"
            "    public int subtract(int value) {\n"
            "        total -= value;\n"
            "        return total;\n"
            "    }\n"
            "    public int multiply(int value) {\n"
            "        total *= value;\n"
            "        return total;\n"
            "    }\n"
            "}\n"
        )
        chunks = chunk_text_code_aware("Large.java", source, max_chars=150)
        symbols = [chunk.symbol for chunk in chunks]
        self.assertIn("Large", symbols)
        self.assertIn("Large.add", symbols)
        self.assertIn("Large.subtract", symbols)
        self.assertIn("Large.multiply", symbols)
        for chunk in chunks:
            self.assertTrue(
                chunk.symbol == "Large" or chunk.symbol.startswith("Large.")
            )
            self.assertLessEqual(len(chunk.text), 150)

    def test_java_parse_error_falls_back_to_simple(self):
        bad_java = "public class Broken { void run( { int x = ; }\n"
        self.assertEqual(
            chunk_text_code_aware("Broken.java", bad_java),
            chunk_text("Broken.java", bad_java),
        )

    def test_java_oversized_method_is_split_safely(self):
        body = "\n".join(
            f"        total += {number};" for number in range(60)
        )
        source = (
            "public class Huge {\n"
            "    public int compute() {\n"
            f"{body}\n"
            "        return total;\n"
            "    }\n"
            "}\n"
        )
        chunks = chunk_text_code_aware("Huge.java", source, max_chars=220)
        method_chunks = [
            chunk for chunk in chunks if chunk.symbol == "Huge.compute"
        ]
        self.assertGreater(len(method_chunks), 1)
        self.assertTrue(all(len(chunk.text) <= 220 for chunk in method_chunks))
        self.assertEqual(method_chunks[0].start_line, 2)
        self.assertIn("public int compute()", method_chunks[0].text)
        self.assertEqual(
            method_chunks[-1].end_line, len(source.splitlines()) - 1
        )


class FetchTextFilesTests(unittest.TestCase):
    def test_skips_binary_oversized_invalid_and_fetches_text(self):
        files = [
            {"path": "a.py", "size": 5},
            {"path": "b.png", "size": 5},
            {"path": "big.py", "size": MAX_FILE_SIZE_BYTES + 1},
            {"path": "nul.py", "size": 4},
            {"path": "bad.py", "size": 2},
            {"path": "dir/c.py", "size": 3},
        ]
        responses = {
            "https://raw.githubusercontent.com/acme/demo/main/a.py": b"hello",
            "https://raw.githubusercontent.com/acme/demo/main/nul.py": b"a\x00bc",
            "https://raw.githubusercontent.com/acme/demo/main/bad.py": b"\xff\xfe",
            "https://raw.githubusercontent.com/acme/demo/main/dir/c.py": b"abc",
        }
        fetcher = FakeFetcher(responses)
        result = fetch_text_files("acme", "demo", "main", files, fetch_bytes=fetcher)
        self.assertEqual(result, [("a.py", "hello"), ("dir/c.py", "abc")])
        self.assertNotIn("https://raw.githubusercontent.com/acme/demo/main/b.png", fetcher.urls)
        self.assertNotIn("https://raw.githubusercontent.com/acme/demo/main/big.py", fetcher.urls)

    def test_total_size_limit_skips_later_files_with_warning(self):
        files = [{"path": "a.py", "size": 4}, {"path": "b.py", "size": 4}]
        responses = {
            "https://raw.githubusercontent.com/acme/demo/main/a.py": b"1234",
            "https://raw.githubusercontent.com/acme/demo/main/b.py": b"5678",
        }
        warnings = []
        with mock.patch("backend.search.MAX_TOTAL_FILE_BYTES", 5):
            result = fetch_text_files(
                "acme",
                "demo",
                "main",
                files,
                fetch_bytes=FakeFetcher(responses),
                warnings=warnings,
            )
        self.assertEqual(result, [("a.py", "1234")])
        self.assertTrue(any("b.py" in warning and "total text limit" in warning for warning in warnings))

    def test_large_files_and_total_over_old_caps_are_included(self):
        files = [{"path": f"f{index}.md", "size": 150_000} for index in range(8)]
        data = b"x" * 150_000
        responses = {
            f"https://raw.githubusercontent.com/acme/demo/main/{entry['path']}": data
            for entry in files
        }
        warnings = []
        result = fetch_text_files(
            "acme",
            "demo",
            "main",
            files,
            fetch_bytes=FakeFetcher(responses),
            warnings=warnings,
        )
        self.assertEqual(len(result), 8)
        self.assertEqual(warnings, [])

    def test_reports_warnings_for_all_dropped_files(self):
        files = [
            {"path": "logo.png", "size": 10},
            {"path": "huge.py", "size": MAX_FILE_SIZE_BYTES + 1},
            {"path": "empty.py", "size": 0},
            {"path": "nul.py", "size": 4},
            {"path": "bad.py", "size": 2},
            {"path": "missing.py", "size": 3},
            {"path": "ok.py", "size": 2},
        ]
        responses = {
            "https://raw.githubusercontent.com/acme/demo/main/nul.py": b"a\x00bc",
            "https://raw.githubusercontent.com/acme/demo/main/bad.py": b"\xff\xfe",
            "https://raw.githubusercontent.com/acme/demo/main/missing.py": None,
            "https://raw.githubusercontent.com/acme/demo/main/ok.py": b"ok",
        }
        warnings = []
        result = fetch_text_files(
            "acme",
            "demo",
            "main",
            files,
            fetch_bytes=FakeFetcher(responses),
            warnings=warnings,
        )
        self.assertEqual(result, [("ok.py", "ok")])
        joined = "\n".join(warnings)
        for path in ["logo.png", "huge.py", "empty.py", "nul.py", "bad.py", "missing.py"]:
            with self.subTest(path=path):
                self.assertIn(path, joined)
        self.assertEqual(len(warnings), 6)

    def test_escapes_branch_and_path(self):
        files = [{"path": "dir/a b.py", "size": 2}]
        fetcher = FakeFetcher(
            {
                "https://raw.githubusercontent.com/acme/demo/release/1.0/dir/a%20b.py": b"ok"
            }
        )
        result = fetch_text_files(
            "acme", "demo", "release/1.0", files, fetch_bytes=fetcher
        )
        self.assertEqual(result, [("dir/a b.py", "ok")])


class SearchTests(unittest.TestCase):
    def test_cosine_similarity(self):
        self.assertAlmostEqual(cosine_similarity([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(cosine_similarity([1, 0], [0, 1]), 0.0)
        self.assertEqual(cosine_similarity([0, 0], [1, 1]), 0.0)
        self.assertEqual(cosine_similarity([1], [1, 2]), 0.0)

    def test_search_index_ranks_and_keeps_file_lines(self):
        index = RepoIndex(
            owner="acme",
            repo="demo",
            default_branch="main",
            file_count=2,
            chunks=[
                Chunk("a.py", 1, 2, "python text"),
                Chunk("b.py", 5, 6, "react text"),
            ],
            vectors=[[1.0, 0.0], [0.0, 1.0]],
        )
        results = search_index(index, "find python", top_k=1, embed_query=lambda q: [1.0, 0.0])
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["path"], "a.py")
        self.assertEqual((results[0]["start_line"], results[0]["end_line"]), (1, 2))
        self.assertAlmostEqual(results[0]["score"], 1.0)

    def test_question_and_top_k_limits(self):
        index = RepoIndex("a", "b", "main", 0, [], [])
        for bad_question in ["", "   ", "x" * (MAX_QUESTION_LENGTH + 1)]:
            with self.subTest(question=bad_question[:10]):
                with self.assertRaises(SearchInputError):
                    search_index(index, bad_question)
        for bad_top_k in [0, 11]:
            with self.subTest(top_k=bad_top_k):
                with self.assertRaises(SearchInputError):
                    search_index(index, "hello", top_k=bad_top_k, embed_query=lambda q: [1.0])

    def test_build_index_and_search_repo_end_to_end(self):
        clear_index_cache()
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
        fetcher = FakeFetcher(responses)
        passages = []

        def fake_embed_passages(texts):
            passages.extend(texts)
            return [[1.0, 0.0] for _ in texts]

        result = search_repo(
            "https://github.com/acme/demo",
            "where is hello?",
            top_k=3,
            fetch_json=fetcher,
            fetch_bytes=FakeFetcher({raw_url: b"hello = 1\nworld = 2\n"}),
            embed_passages=fake_embed_passages,
            embed_query=lambda q: [1.0, 0.0],
            index_dir=None,
        )
        self.assertEqual(result["owner"], "acme")
        self.assertEqual(result["commit"], "abc123")
        self.assertEqual(result["indexing"]["source"], "built")
        self.assertEqual(result["chunk_count"], 1)
        self.assertEqual(result["results"][0]["path"], "a.py")
        self.assertEqual(result["results"][0]["start_line"], 1)
        self.assertEqual(result["results"][0]["end_line"], 2)
        self.assertEqual(result["warnings"], [])
        self.assertIn("hello = 1", passages[0])
        for key in [
            "download_seconds",
            "chunking_seconds",
            "embedding_seconds",
            "total_seconds",
        ]:
            self.assertIn(key, result["indexing"]["timings"])
            self.assertGreaterEqual(result["indexing"]["timings"][key], 0.0)

    def test_index_is_reused_from_disk_after_memory_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            clear_index_cache()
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
            fetch_bytes_calls = []
            embed_calls = []

            def fetch_bytes(url):
                fetch_bytes_calls.append(url)
                return b"hello = 1\nworld = 2\n"

            def embed_passages(texts):
                embed_calls.append(texts)
                return [[1.0, 0.0] for _ in texts]

            first = search_repo(
                "https://github.com/acme/demo",
                "where is hello?",
                fetch_json=FakeFetcher(responses),
                fetch_bytes=fetch_bytes,
                embed_passages=embed_passages,
                embed_query=lambda q: [1.0, 0.0],
                index_dir=tmp,
            )
            self.assertEqual(first["indexing"]["source"], "built")
            self.assertEqual(fetch_bytes_calls, [raw_url])
            self.assertEqual(len(embed_calls), 1)
            cached_files = list(Path(tmp).iterdir())
            self.assertEqual(len(cached_files), 1)
            self.assertIn("acme__demo__abc123", cached_files[0].name)

            clear_index_cache()  # simulate backend restart
            json_calls = []

            def fetch_json_disk(url):
                json_calls.append(url)
                return responses[url]

            def fail(*args, **kwargs):
                raise AssertionError("cached index should avoid downloads/embeddings")

            second = search_repo(
                "https://github.com/acme/demo",
                "where is hello?",
                fetch_json=fetch_json_disk,
                fetch_bytes=fail,
                embed_passages=fail,
                embed_query=lambda q: [1.0, 0.0],
                index_dir=tmp,
            )
            self.assertEqual(json_calls, [commit_url])
            self.assertEqual(second["indexing"]["source"], "disk")
            self.assertEqual(second["chunk_count"], first["chunk_count"])
            self.assertEqual(second["results"][0]["path"], "a.py")
            self.assertGreaterEqual(second["indexing"]["load_seconds"], 0.0)
            self.assertIn("download_seconds", second["indexing"]["timings"])

    def test_code_aware_reuses_simple_embeddings_and_both_stay_cached(self):
        clear_index_cache()
        commit_url = "https://api.github.com/repos/acme/demo/commits?per_page=1"
        meta_url = "https://api.github.com/repos/acme/demo"
        tree_url = "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1"
        raw_url = "https://raw.githubusercontent.com/acme/demo/main/main.rs"
        source = "fn main() {\n    println!(\"hi\");\n}\n"
        responses = {
            commit_url: [{"sha": "abc123"}],
            meta_url: {"size": 10, "private": False, "default_branch": "main"},
            tree_url: {
                "truncated": False,
                "tree": [
                    {
                        "path": "main.rs",
                        "type": "blob",
                        "size": len(source),
                    }
                ],
            },
        }
        embed_calls = []

        def embed_passages(texts):
            embed_calls.append(list(texts))
            return [[1.0, 0.0] for _ in texts]

        kwargs = {
            "fetch_json": FakeFetcher(responses),
            "fetch_bytes": FakeFetcher({raw_url: source.encode()}),
            "embed_passages": embed_passages,
            "embed_query": lambda q: [1.0, 0.0],
            "index_dir": None,
        }
        simple = search_repo(
            "https://github.com/acme/demo", "what is main?", mode="simple", **kwargs
        )
        code_aware = search_repo(
            "https://github.com/acme/demo", "what is main?", mode="code-aware", **kwargs
        )
        self.assertEqual(simple["indexing"]["source"], "built")
        self.assertEqual(code_aware["indexing"]["source"], "built")
        self.assertEqual(code_aware["chunk_count"], simple["chunk_count"])
        self.assertEqual(code_aware["indexing"]["timings"]["embedding_seconds"], 0.0)
        self.assertEqual(len(embed_calls), 1)
        again_simple = search_repo(
            "https://github.com/acme/demo", "what is main?", mode="simple", **kwargs
        )
        again_code = search_repo(
            "https://github.com/acme/demo", "what is main?", mode="code-aware", **kwargs
        )
        self.assertEqual(again_simple["indexing"]["source"], "memory")
        self.assertEqual(again_code["indexing"]["source"], "memory")
        self.assertEqual(len(embed_calls), 1)

    def test_concurrent_requests_share_one_index_build(self):
        clear_index_cache()
        commit_url = "https://api.github.com/repos/acme/demo/commits?per_page=1"
        meta_url = "https://api.github.com/repos/acme/demo"
        tree_url = "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1"
        raw_url = "https://raw.githubusercontent.com/acme/demo/main/a.py"
        source = b"hello = 1\nworld = 2\n"
        responses = {
            commit_url: [{"sha": "abc123"}],
            meta_url: {"size": 10, "private": False, "default_branch": "main"},
            tree_url: {
                "truncated": False,
                "tree": [
                    {"path": "a.py", "type": "blob", "size": len(source)}
                ],
            },
        }
        started = threading.Event()
        release = threading.Event()
        embed_calls = []
        results = []
        errors = []

        def embed_passages(texts):
            embed_calls.append(list(texts))
            started.set()
            release.wait(timeout=2)
            return [[1.0, 0.0] for _ in texts]

        def run_search():
            try:
                results.append(
                    search_repo(
                        "https://github.com/acme/demo",
                        "where is hello?",
                        fetch_json=lambda url: responses[url],
                        fetch_bytes=lambda url: source,
                        embed_passages=embed_passages,
                        embed_query=lambda q: [1.0, 0.0],
                        index_dir=None,
                    )
                )
            except Exception as exc:  # pragma: no cover - surfaced below
                errors.append(exc)

        first = threading.Thread(target=run_search)
        second = threading.Thread(target=run_search)
        first.start()
        self.assertTrue(started.wait(timeout=2))
        second.start()
        time.sleep(0.1)
        self.assertEqual(len(embed_calls), 1)
        release.set()
        first.join(timeout=2)
        second.join(timeout=2)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        self.assertEqual(len(embed_calls), 1)
        self.assertEqual(
            sorted(result["indexing"]["source"] for result in results),
            ["built", "memory"],
        )

    def test_prebuilt_repo_loads_without_github_or_embeddings(self):
        clear_index_cache()
        with tempfile.TemporaryDirectory() as tmp:
            payload = {
                "owner": "acme",
                "repo": "demo",
                "default_branch": "main",
                "file_count": 1,
                "commit": "prebuilt123",
                "warnings": [],
                "timings": {
                    "download_seconds": 1.0,
                    "chunking_seconds": 0.1,
                    "embedding_seconds": 2.0,
                    "total_seconds": 3.1,
                },
                "chunks": [
                    {
                        "path": "a.py",
                        "start_line": 1,
                        "end_line": 2,
                        "text": "hello = 1",
                    }
                ],
                "vectors": [[1.0, 0.0]],
            }
            path = Path(tmp) / "acme__demo__prebuilt123.json.gz"
            with gzip.open(path, "wt", encoding="utf-8") as handle:
                json.dump(payload, handle)

            def fail(*args, **kwargs):
                raise AssertionError("prebuilt repo must not call GitHub or embed")

            result = search_repo(
                "https://github.com/acme/demo",
                "where is hello?",
                fetch_json=fail,
                fetch_bytes=fail,
                embed_passages=fail,
                embed_query=lambda q: [1.0, 0.0],
                index_dir=None,
                prebuilt_dir=tmp,
            )
            self.assertEqual(result["indexing"]["source"], "prebuilt")
            self.assertEqual(result["commit"], "prebuilt123")
            self.assertEqual(result["results"][0]["path"], "a.py")
            self.assertEqual(result["results"][0]["start_line"], 1)

            second = search_repo(
                "https://github.com/acme/demo",
                "where is hello?",
                fetch_json=fail,
                fetch_bytes=fail,
                embed_passages=fail,
                embed_query=lambda q: [1.0, 0.0],
                index_dir=None,
                prebuilt_dir=tmp,
            )
            self.assertEqual(second["indexing"]["source"], "memory")

    def test_bundled_demo_repo_loads_without_calling_github(self):
        clear_index_cache()

        def fail(*args, **kwargs):
            raise AssertionError("bundled demo must not call GitHub or embed")

        index, source, _ = get_index(
            "https://github.com/zidi-abderrahmen/tawsil-food",
            fetch_json=fail,
            fetch_bytes=fail,
            embed_passages=fail,
            index_dir=None,
        )
        self.assertEqual(source, "prebuilt")
        self.assertEqual(index.owner, "zidi-abderrahmen")
        self.assertEqual(index.repo, "tawsil-food")
        self.assertGreater(len(index.chunks), 0)
        self.assertEqual(len(index.chunks), len(index.vectors))

    def test_build_index_code_aware_mode_records_symbols(self):
        meta_url = "https://api.github.com/repos/acme/demo"
        tree_url = "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1"
        raw_url = "https://raw.githubusercontent.com/acme/demo/main/app.py"
        source = "import os\n\ndef run():\n    return os.name\n"
        index = build_index(
            "https://github.com/acme/demo",
            fetch_json=FakeFetcher(
                {
                    meta_url: {"size": 10, "private": False, "default_branch": "main"},
                    tree_url: {
                        "truncated": False,
                        "tree": [
                            {
                                "path": "app.py",
                                "type": "blob",
                                "size": len(source),
                            }
                        ],
                    },
                }
            ),
            fetch_bytes=FakeFetcher({raw_url: source.encode()}),
            embed_passages=lambda texts: [[1.0] for _ in texts],
            mode="code-aware",
        )
        self.assertEqual(index.mode, "code-aware")
        self.assertEqual({chunk.symbol for chunk in index.chunks}, {"module", "run"})

    def test_invalid_chunk_mode_is_rejected_before_fetching(self):
        with self.assertRaises(SearchInputError):
            build_index(
                "https://github.com/acme/demo",
                fetch_json=lambda url: (_ for _ in ()).throw(
                    AssertionError("should not fetch")
                ),
                mode="unknown",
            )

    def test_build_index_includes_and_chunks_sql_files(self):
        meta_url = "https://api.github.com/repos/acme/demo"
        tree_url = "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1"
        raw_url = "https://raw.githubusercontent.com/acme/demo/main/db/schema.sql"
        sql_text = "\n".join(f"SELECT {n};" for n in range(1, 46))
        index = build_index(
            "https://github.com/acme/demo",
            fetch_json=FakeFetcher(
                {
                    meta_url: {"size": 10, "private": False, "default_branch": "main"},
                    tree_url: {
                        "truncated": False,
                        "tree": [{"path": "db/schema.sql", "type": "blob", "size": len(sql_text)}],
                    },
                }
            ),
            fetch_bytes=FakeFetcher({raw_url: sql_text.encode()}),
            embed_passages=lambda texts: [[1.0] for _ in texts],
        )
        self.assertEqual(len(index.chunks), 2)
        self.assertEqual(
            [(c.path, c.start_line, c.end_line) for c in index.chunks],
            [("db/schema.sql", 1, 40), ("db/schema.sql", 41, 45)],
        )

    def test_build_index_rejects_chunks_over_limit_before_embedding(self):
        meta_url = "https://api.github.com/repos/acme/demo"
        tree_url = "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1"
        raw_url = "https://raw.githubusercontent.com/acme/demo/main/a.py"
        text = "\n".join(f"line {n}" for n in range(1, 6041))  # 151 chunks
        embed_calls = []
        progress = []

        def fail_embed(texts):
            embed_calls.append(texts)
            raise AssertionError("over-limit repo must be rejected before embedding")

        with self.assertRaises(RepoTooManyChunks) as context:
            build_index(
                "https://github.com/acme/demo",
                fetch_json=FakeFetcher(
                    {
                        meta_url: {
                            "size": 10,
                            "private": False,
                            "default_branch": "main",
                        },
                        tree_url: {
                            "truncated": False,
                            "tree": [
                                {
                                    "path": "a.py",
                                    "type": "blob",
                                    "size": len(text),
                                }
                            ],
                        },
                    }
                ),
                fetch_bytes=FakeFetcher({raw_url: text.encode()}),
                embed_passages=fail_embed,
                progress=progress.append,
            )
        self.assertEqual(embed_calls, [])
        message = str(context.exception)
        self.assertIn("150", message)
        self.assertIn("too large", message.lower())
        stages = [event["stage"] for event in progress]
        self.assertIn("download", stages)
        self.assertIn("chunking", stages)
        self.assertNotIn("embedding", stages)
        self.assertEqual(MAX_CHUNKS, 150)

    def test_build_index_reports_progress_including_embedding_batches(self):
        meta_url = "https://api.github.com/repos/acme/demo"
        tree_url = "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1"
        raw_url = "https://raw.githubusercontent.com/acme/demo/main/a.py"
        text = "\n".join(f"line {n}" for n in range(1, 161))  # 4 chunks
        progress = []
        index = build_index(
            "https://github.com/acme/demo",
            fetch_json=FakeFetcher(
                {
                    meta_url: {"size": 10, "private": False, "default_branch": "main"},
                    tree_url: {
                        "truncated": False,
                        "tree": [{"path": "a.py", "type": "blob", "size": len(text)}],
                    },
                }
            ),
            fetch_bytes=FakeFetcher({raw_url: text.encode()}),
            embed_passages=lambda texts: [[1.0] for _ in texts],
            progress=progress.append,
            embed_batch_size=2,
        )
        self.assertEqual(len(index.chunks), 4)
        stages = [event["stage"] for event in progress]
        self.assertIn("listing", stages)
        self.assertIn("download", stages)
        self.assertIn("chunking", stages)
        self.assertIn("embedding", stages)
        embed_events = [
            (event["current"], event["total"])
            for event in progress
            if event["stage"] == "embedding"
        ]
        self.assertEqual(embed_events, [(0, 4), (2, 4), (4, 4)])
        download_event = next(
            event for event in progress if event["stage"] == "download"
        )
        self.assertEqual((download_event["current"], download_event["total"]), (1, 1))

    def test_bundled_markupsafe_demo_loads_simple_and_code_aware_without_github(self):
        def fail(*args, **kwargs):
            raise AssertionError("bundled demo must not call GitHub or embed")

        clear_index_cache()
        simple, source, _ = get_index(
            "https://github.com/pallets/markupsafe",
            fetch_json=fail,
            fetch_bytes=fail,
            embed_passages=fail,
            index_dir=None,
            mode="simple",
        )
        self.assertEqual(source, "prebuilt")
        self.assertEqual(simple.owner, "pallets")
        self.assertEqual(simple.repo, "markupsafe")
        self.assertEqual(simple.mode, "simple")
        self.assertEqual(len(simple.chunks), 81)
        self.assertTrue(all(chunk.symbol == "" for chunk in simple.chunks))
        self.assertEqual(len(simple.chunks), len(simple.vectors))

        clear_index_cache()
        code, source, _ = get_index(
            "https://github.com/pallets/markupsafe",
            fetch_json=fail,
            fetch_bytes=fail,
            embed_passages=fail,
            index_dir=None,
            mode="code-aware",
        )
        self.assertEqual(source, "prebuilt")
        self.assertEqual(code.mode, "code-aware")
        self.assertGreater(len(code.chunks), 0)
        self.assertEqual(len(code.chunks), len(code.vectors))
        symbols = {chunk.symbol for chunk in code.chunks}
        self.assertIn("Markup", symbols)


if __name__ == "__main__":
    unittest.main()
