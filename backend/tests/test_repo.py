import io
import json
import os
import unittest
import urllib.error
from unittest import mock

from backend import repo, search
from backend.repo import (
    MAX_FILES,
    MAX_REPO_SIZE_KB,
    MAX_URL_LENGTH,
    GitHubAPIError,
    InvalidRepoUrl,
    RepoNotFound,
    RepoTooLarge,
    TooManyFiles,
    _github_headers,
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

    def test_rejects_private_repo_without_fetching_tree(self):
        fetcher = FakeFetcher(
            {
                "https://api.github.com/repos/acme/demo": self._meta(private=True),
            }
        )
        with self.assertRaises(RepoNotFound):
            list_repo_files("https://github.com/acme/demo", fetch_json=fetcher)
        self.assertEqual(len(fetcher.urls), 1)

    def test_rejects_private_visibility_even_with_token(self):
        fetcher = FakeFetcher(
            {
                "https://api.github.com/repos/acme/demo": self._meta(
                    private=False, visibility="private"
                ),
            }
        )
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "secret-token"}):
            with self.assertRaises(RepoNotFound):
                list_repo_files("https://github.com/acme/demo", fetch_json=fetcher)
        self.assertEqual(len(fetcher.urls), 1)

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


class GitHubTokenHeaderTests(unittest.TestCase):
    def test_token_sent_only_to_github_hosts(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "secret-token"}):
            for url in [
                "https://api.github.com/repos/a/b",
                "https://raw.githubusercontent.com/a/b/main/x.py",
                "https://github.com/a/b",
            ]:
                with self.subTest(url=url):
                    self.assertEqual(
                        _github_headers(url).get("Authorization"),
                        "Bearer secret-token",
                    )
            self.assertNotIn(
                "Authorization", _github_headers("https://example.com/a/b")
            )

    def test_no_token_header_when_env_missing_or_blank(self):
        for value in [None, "", "   "]:
            env = {} if value is None else {"GITHUB_TOKEN": value}
            with self.subTest(value=value), mock.patch.dict(os.environ, env, clear=True):
                headers = _github_headers("https://api.github.com/repos/a/b")
                self.assertNotIn("Authorization", headers)

    def test_json_request_sends_token_header(self):
        response = mock.Mock()
        response.read.return_value = json.dumps({"ok": True}).encode()
        response.__enter__ = mock.Mock(return_value=response)
        response.__exit__ = mock.Mock(return_value=False)
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "secret-token"}):
            with mock.patch("urllib.request.urlopen", return_value=response) as urlopen:
                repo._request_json("https://api.github.com/repos/a/b")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer secret-token")

    def test_file_download_sends_token_header(self):
        response = mock.Mock()
        response.read.return_value = b"hello"
        response.__enter__ = mock.Mock(return_value=response)
        response.__exit__ = mock.Mock(return_value=False)
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "secret-token"}):
            with mock.patch("urllib.request.urlopen", return_value=response) as urlopen:
                data = search._request_bytes(
                    "https://raw.githubusercontent.com/a/b/main/x.py"
                )
        self.assertEqual(data, b"hello")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer secret-token")

    def test_token_never_logged_or_returned_in_errors(self):
        error = urllib.error.HTTPError(
            "https://api.github.com/repos/a/b",
            403,
            "err",
            {},
            io.BytesIO(b""),
        )
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "secret-token"}):
            with mock.patch("urllib.request.urlopen", side_effect=error):
                with self.assertNoLogs("backend", level="DEBUG"):
                    with self.assertRaises(GitHubAPIError) as context:
                        repo._request_json("https://api.github.com/repos/a/b")
        self.assertNotIn("secret-token", str(context.exception))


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
