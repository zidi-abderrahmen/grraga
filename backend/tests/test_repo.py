import io
import json
import unittest
import urllib.error
from unittest import mock

from backend import repo
from backend.repo import (
    MAX_FILES,
    MAX_REPO_SIZE_KB,
    MAX_URL_LENGTH,
    GitHubAPIError,
    InvalidRepoUrl,
    RepoNotFound,
    RepoTooLarge,
    TooManyFiles,
    list_repo_files,
    parse_repo_url,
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


class ParseRepoUrlTests(unittest.TestCase):
    def test_accepts_normal_and_git_urls(self):
        self.assertEqual(
            parse_repo_url("https://github.com/pallets/flask"),
            ("pallets", "flask"),
        )
        self.assertEqual(
            parse_repo_url("  https://github.com/pallets/flask/  "),
            ("pallets", "flask"),
        )
        self.assertEqual(
            parse_repo_url("https://github.com/pallets/flask.git"),
            ("pallets", "flask"),
        )

    def test_rejects_bad_urls(self):
        bad_urls = [
            "",
            "http://github.com/pallets/flask",
            "https://gitlab.com/pallets/flask",
            "https://github.com/pallets",
            "https://github.com/pallets/flask/tree/main",
            "https://github.com/pallets/flask?tab=readme",
            "https://github.com/pallets/..",
            "https://github.com/pallets/fla sh",
            "https://github.com/pallets/flask" + "a" * MAX_URL_LENGTH,
        ]
        for url in bad_urls:
            with self.subTest(url=url):
                with self.assertRaises(InvalidRepoUrl):
                    parse_repo_url(url)


class ListRepoFilesTests(unittest.TestCase):
    def _meta(self, **overrides):
        meta = {"size": 100, "private": False, "default_branch": "main"}
        meta.update(overrides)
        return meta

    def test_lists_blobs_only_sorted(self):
        fetcher = FakeFetcher(
            {
                "https://api.github.com/repos/acme/demo": self._meta(),
                "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1": {
                    "truncated": False,
                    "tree": [
                        {"path": "src", "type": "tree"},
                        {"path": "src/b.py", "type": "blob", "size": 20},
                        {"path": "README.md", "type": "blob", "size": 10},
                        {"path": "sub", "type": "commit"},
                    ],
                },
            }
        )
        result = list_repo_files("https://github.com/acme/demo", fetch_json=fetcher)
        self.assertEqual(result["file_count"], 2)
        self.assertEqual(
            result["files"],
            [
                {"path": "README.md", "size": 10},
                {"path": "src/b.py", "size": 20},
            ],
        )
        self.assertEqual(result["default_branch"], "main")
        self.assertEqual(len(fetcher.urls), 2)

    def test_rejects_large_repo_before_fetching_tree(self):
        fetcher = FakeFetcher(
            {
                "https://api.github.com/repos/acme/demo": self._meta(
                    size=MAX_REPO_SIZE_KB + 1
                )
            }
        )
        with self.assertRaises(RepoTooLarge):
            list_repo_files("https://github.com/acme/demo", fetch_json=fetcher)
        self.assertEqual(len(fetcher.urls), 1)

    def test_rejects_too_many_files(self):
        tree = {
            "truncated": False,
            "tree": [
                {"path": f"f{i}.py", "type": "blob", "size": 1}
                for i in range(MAX_FILES + 1)
            ],
        }
        fetcher = FakeFetcher(
            {
                "https://api.github.com/repos/acme/demo": self._meta(),
                "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1": tree,
            }
        )
        with self.assertRaises(TooManyFiles):
            list_repo_files("https://github.com/acme/demo", fetch_json=fetcher)

    def test_rejects_truncated_tree(self):
        fetcher = FakeFetcher(
            {
                "https://api.github.com/repos/acme/demo": self._meta(),
                "https://api.github.com/repos/acme/demo/git/trees/main?recursive=1": {
                    "truncated": True,
                    "tree": [],
                },
            }
        )
        with self.assertRaises(TooManyFiles):
            list_repo_files("https://github.com/acme/demo", fetch_json=fetcher)

    def test_rejects_private_repo(self):
        fetcher = FakeFetcher(
            {
                "https://api.github.com/repos/acme/demo": self._meta(private=True),
            }
        )
        with self.assertRaises(RepoNotFound):
            list_repo_files("https://github.com/acme/demo", fetch_json=fetcher)

    def test_quotes_branch_name(self):
        fetcher = FakeFetcher(
            {
                "https://api.github.com/repos/acme/demo": self._meta(
                    default_branch="release/1.0"
                ),
                "https://api.github.com/repos/acme/demo/git/trees/release%2F1.0?recursive=1": {
                    "truncated": False,
                    "tree": [],
                },
            }
        )
        result = list_repo_files("https://github.com/acme/demo", fetch_json=fetcher)
        self.assertEqual(result["file_count"], 0)


class RequestJsonTests(unittest.TestCase):
    def _http_error(self, code):
        return urllib.error.HTTPError(
            "https://api.github.com/x", code, "err", {}, io.BytesIO(b"")
        )

    def test_404_maps_to_repo_not_found(self):
        with mock.patch(
            "urllib.request.urlopen",
            side_effect=self._http_error(404),
        ):
            with self.assertRaises(RepoNotFound):
                repo._request_json("https://api.github.com/repos/a/b")

    def test_403_maps_to_github_api_error(self):
        with mock.patch(
            "urllib.request.urlopen",
            side_effect=self._http_error(403),
        ):
            with self.assertRaises(GitHubAPIError):
                repo._request_json("https://api.github.com/repos/a/b")

    def test_reads_json_response(self):
        response = mock.Mock()
        response.read.return_value = json.dumps({"ok": True}).encode()
        response.__enter__ = mock.Mock(return_value=response)
        response.__exit__ = mock.Mock(return_value=False)
        with mock.patch("urllib.request.urlopen", return_value=response):
            self.assertEqual(
                repo._request_json("https://api.github.com/repos/a/b"),
                {"ok": True},
            )


if __name__ == "__main__":
    unittest.main()
