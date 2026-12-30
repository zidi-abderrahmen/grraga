import json
import unittest

from backend.eval_retrieval import (
    QUESTIONS_PATH,
    RESULTS_PATH,
    chunk_matches,
)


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


if __name__ == "__main__":
    unittest.main()
