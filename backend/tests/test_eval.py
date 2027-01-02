import json
import unittest

from backend.chunking import Chunk
from backend.eval_retrieval import (
    JAVA_QUESTIONS_PATH,
    JAVA_RESULTS_PATH,
    QUESTIONS_PATH,
    RESULTS_PATH,
    chunk_matches,
    evaluate_mode,
)
from backend.search import RepoIndex


class RetrievalEvalTests(unittest.TestCase):
    def test_chunk_matching_requires_expected_file_and_function(self):
        expected = {
            "expected_file": "src/markupsafe/__init__.py",
            "expected_function": "escape",
            "match_name": "escape",
        }
        self.assertFalse(
            chunk_matches(
                {
                    "path": "docs/index.rst",
                    "symbol": "escape",
                    "text": "def escape(x):",
                },
                expected,
            )
        )
        self.assertTrue(
            chunk_matches(
                {
                    "path": "src/markupsafe/__init__.py",
                    "symbol": "escape",
                    "text": "def escape(x):",
                },
                expected,
            )
        )
        self.assertFalse(
            chunk_matches(
                {
                    "path": "src/markupsafe/__init__.py",
                    "symbol": "",
                    "text": "def escape_silent(x):",
                },
                expected,
            )
        )
        self.assertTrue(
            chunk_matches(
                {
                    "path": "src/markupsafe/__init__.py",
                    "symbol": "Markup.__html_format__",
                    "text": "    def __html_format__(self):",
                },
                {
                    "expected_file": "src/markupsafe/__init__.py",
                    "expected_function": "Markup.__html_format__",
                    "match_name": "__html_format__",
                },
            )
        )

    def test_chunk_matching_handles_merged_and_split_chunks_consistently(self):
        expected = {
            "expected_file": "src/markupsafe/__init__.py",
            "expected_function": "escape",
            "match_name": "escape",
        }
        self.assertTrue(
            chunk_matches(
                {
                    "path": "src/markupsafe/__init__.py",
                    "symbol": "",
                    "text": "def escape(s):\n    ...\n\ndef escape_silent(s):",
                },
                expected,
            )
        )
        self.assertFalse(
            chunk_matches(
                {
                    "path": "src/markupsafe/__init__.py",
                    "symbol": "Markup.escape",
                    "text": "    def escape(cls, s):\n        ...",
                },
                expected,
            )
        )
        merged_expected = {
            "expected_file": "src/markupsafe/__init__.py",
            "expected_function": "Markup.unescape",
            "match_name": "unescape",
        }
        merged_chunk = {
            "path": "src/markupsafe/__init__.py",
            "symbol": "Markup.rsplit, Markup.splitlines, Markup.unescape",
            "text": "    def rsplit(...):\n        ...\n    def unescape(self):\n        ...",
        }
        self.assertTrue(chunk_matches(merged_chunk, merged_expected))
        self.assertFalse(
            chunk_matches(
                merged_chunk,
                {
                    "expected_file": "src/markupsafe/__init__.py",
                    "expected_function": "Markup.format",
                    "match_name": "format",
                },
            )
        )
        self.assertFalse(
            chunk_matches(
                {
                    "path": "src/markupsafe/__init__.py",
                    "symbol": "Markup.escape",
                    "text": "        return self.escape(value)",
                },
                expected,
            )
        )

    def test_java_method_matching_requires_declaration_not_call(self):
        expected = {
            "expected_file": "src/main/java/org/example/Library.java",
            "expected_method": "Library.registerUser",
            "match_name": "registerUser",
        }
        self.assertTrue(
            chunk_matches(
                {
                    "path": "src/main/java/org/example/Library.java",
                    "symbol": "",
                    "text": (
                        "    public void registerUser(\n"
                        "            @NonNull final String UserName\n"
                        "    ){\n"
                    ),
                },
                expected,
            )
        )
        self.assertFalse(
            chunk_matches(
                {
                    "path": "src/main/java/org/example/Library.java",
                    "symbol": "Library.reserveBook",
                    "text": "        library.registerUser(username, first, last, phone, email);",
                },
                expected,
            )
        )
        self.assertFalse(
            chunk_matches(
                {
                    "path": "src/main/java/org/example/Library.java",
                    "symbol": "Library.registerUser",
                    "text": "        pstmt.setString(1, UserName);",
                },
                expected,
            )
        )
        self.assertFalse(
            chunk_matches(
                {
                    "path": "src/main/java/org/example/Main.java",
                    "symbol": "",
                    "text": "    public void registerUser() {",
                },
                expected,
            )
        )
        self.assertTrue(
            chunk_matches(
                {
                    "path": "src/main/java/org/example/Main.java",
                    "symbol": "",
                    "text": "    public static void main(String[] args) {",
                },
                {
                    "expected_file": "src/main/java/org/example/Main.java",
                    "expected_method": "Main.main",
                    "match_name": "main",
                },
            )
        )

    def test_saved_markupsafe_eval_has_ten_questions_and_scores(self):
        questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(questions["questions"]), 10)
        for question in questions["questions"]:
            self.assertTrue(question["expected_file"])
            self.assertTrue(question["expected_function"])
        results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        self.assertFalse(results["llm_used"])
        self.assertEqual(results["question_count"], 10)
        for mode in ("simple", "code-aware"):
            saved = results["modes"][mode]
            self.assertEqual(saved["total"], 10)
            self.assertEqual(len(saved["questions"]), 10)
            for item in saved["questions"]:
                if item["hit"]:
                    self.assertIn(item["rank"], range(1, 6))
                    self.assertEqual(item["overall_rank"], item["rank"])
                else:
                    self.assertIsNone(item["rank"])
                if item["overall_rank"] is not None:
                    self.assertEqual(
                        item["matching_chunks"][0]["rank"],
                        item["overall_rank"],
                    )

    def test_evaluate_mode_requires_all_methods_and_uses_last_rank(self):
        index = RepoIndex(
            owner="acme",
            repo="demo",
            default_branch="main",
            file_count=1,
            chunks=[
                Chunk(
                    path="src/App.java",
                    start_line=1,
                    end_line=2,
                    text="public void first() {\n}",
                    symbol="App.first",
                ),
                Chunk(
                    path="src/App.java",
                    start_line=3,
                    end_line=4,
                    text="public void second() {\n}",
                    symbol="App.second",
                ),
            ],
            vectors=[[1.0, 0.0], [0.0, 1.0]],
        )
        questions = [
            {
                "id": "q-multi",
                "question": "How do first and second work?",
                "expected_file": "src/App.java",
                "expected_method": "App.first",
                "expected_methods": ["App.first", "App.second"],
                "match_name": "first",
                "match_names": ["first", "second"],
                "require_all_methods": True,
            }
        ]
        full = evaluate_mode(
            index,
            questions,
            top_k=2,
            embed_query=lambda _question: [1.0, 0.0],
        )
        item = full["questions"][0]
        self.assertTrue(item["hit"])
        self.assertEqual(item["rank"], 2)
        self.assertEqual(item["overall_rank"], 2)
        self.assertEqual(
            item["method_ranks"], {"App.first": 1, "App.second": 2}
        )
        limited = evaluate_mode(
            index,
            questions,
            top_k=1,
            embed_query=lambda _question: [1.0, 0.0],
        )
        limited_item = limited["questions"][0]
        self.assertFalse(limited_item["hit"])
        self.assertIsNone(limited_item["rank"])
        self.assertEqual(
            limited_item["method_ranks"], {"App.first": 1, "App.second": None}
        )

    def test_saved_java_eval_is_pinned_to_commit_and_has_scores(self):
        questions = json.loads(JAVA_QUESTIONS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(questions["questions"]), 10)
        self.assertEqual(questions["questions_written_at"], "2027-01-02")
        self.assertTrue(questions["commit"].startswith("8434372"))
        for question in questions["questions"]:
            self.assertTrue(question["expected_file"].endswith(".java"))
            self.assertTrue(question["expected_method"])
            self.assertTrue(question["expected_methods"])
            self.assertTrue(question["require_all_methods"])
            self.assertEqual(
                len(question["expected_methods"]), len(question["match_names"])
            )
        results = json.loads(JAVA_RESULTS_PATH.read_text(encoding="utf-8"))
        self.assertFalse(results["llm_used"])
        self.assertEqual(results["question_count"], 10)
        self.assertEqual(results["commit"], questions["commit"])
        self.assertEqual(results["repo"], "itisaarjan/LibraryManagementSystem")
        for mode in ("simple", "code-aware"):
            saved = results["modes"][mode]
            self.assertEqual(saved["total"], 10)
            self.assertEqual(saved["index_source"], "prebuilt")
            self.assertEqual(len(saved["questions"]), 10)
            for item in saved["questions"]:
                self.assertTrue(item["expected_method"])
                self.assertTrue(item["expected_methods"])
                if item["hit"]:
                    self.assertIn(item["rank"], range(1, 6))
                else:
                    self.assertIsNone(item["rank"])
                for method, method_rank in item["method_ranks"].items():
                    self.assertIn(method, item["expected_methods"])
                    if method_rank is not None:
                        self.assertIn(method_rank, range(1, 6))
                if item["overall_rank"] is not None:
                    ranks = [
                        chunk["rank"] for chunk in item["matching_chunks"]
                    ]
                    self.assertIn(item["overall_rank"], ranks)
                    if len(item["expected_methods"]) == 1:
                        self.assertEqual(
                            item["matching_chunks"][0]["rank"],
                            item["overall_rank"],
                        )
        q03_simple = next(
            item
            for item in results["modes"]["simple"]["questions"]
            if item["id"] == "q03-get-book-name"
        )
        q03_code = next(
            item
            for item in results["modes"]["code-aware"]["questions"]
            if item["id"] == "q03-get-book-name"
        )
        self.assertFalse(q03_simple["hit"])
        self.assertIsNone(q03_simple["rank"])
        self.assertTrue(q03_code["hit"])
        self.assertEqual(q03_code["rank"], 4)
        self.assertEqual(
            q03_code["method_ranks"],
            {"Library.getBookByISBN": 3, "Library.getBookByName": 4},
        )


if __name__ == "__main__":
    unittest.main()
