import unittest
from unittest import mock

from fastapi.testclient import TestClient
from starlette.requests import Request

from backend import main as main_module
from backend.limits import (
    DAILY_MODEL_CALL_LIMIT,
    DailyModelCallLimiter,
    GLOBAL_DAILY_MODEL_CALL_LIMIT,
    get_visitor_ip,
    limiter,
    record_model_call,
    reservation_scope,
)
from backend.repo import (
    MAX_REPO_SIZE_KB,
    InvalidRepoUrl,
    RepoNotFound,
    RepoTooLarge,
    TooManyFiles,
    list_repo_files,
    parse_repo_url,
)


def make_request(headers=None, client=("10.0.0.2", 1234)):
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": [
            (key.lower().encode("latin-1"), value.encode("latin-1"))
            for key, value in (headers or {}).items()
        ],
        "client": client,
        "server": ("example.test", 443),
        "scheme": "https",
        "root_path": "",
        "http_version": "1.1",
    }
    return Request(scope)


def answer_payload():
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


def compare_payload():
    return {
        "question": "where?",
        "saved": False,
        "saved_at": "",
        "model": "groq-model",
        "warning": "",
        "simple": {
            "mode": "simple",
            "ok": True,
            "status": 200,
            "error": "",
            "result": answer_payload(),
        },
        "code_aware": {
            "mode": "code-aware",
            "ok": True,
            "status": 200,
            "error": "",
            "result": answer_payload(),
        },
    }


class VisitorIpTests(unittest.TestCase):
    def test_uses_cf_connecting_ip_when_valid(self):
        request = make_request(
            {"cf-connecting-ip": "203.0.113.7"},
            client=("10.0.0.2", 1234),
        )
        self.assertEqual(get_visitor_ip(request), "203.0.113.7")

    def test_ignores_invalid_cf_connecting_ip(self):
        request = make_request(
            {"cf-connecting-ip": "not-an-ip"},
            client=("10.0.0.2", 1234),
        )
        self.assertEqual(get_visitor_ip(request), "10.0.0.2")

    def test_never_trusts_x_forwarded_for(self):
        request = make_request(
            {"x-forwarded-for": "9.9.9.9, 203.0.113.7"},
            client=("10.0.0.2", 1234),
        )
        self.assertEqual(get_visitor_ip(request), "10.0.0.2")

    def test_falls_back_to_client_host(self):
        without_headers = make_request(client=("192.0.2.9", 4321))
        self.assertEqual(get_visitor_ip(without_headers), "192.0.2.9")


class DailyLimiterTests(unittest.TestCase):
    def test_five_calls_per_ip_per_day_and_next_day_resets(self):
        day = {"value": "2026-12-30"}
        lim = DailyModelCallLimiter(limit=5, today_fn=lambda: day["value"])
        for index in range(5):
            reservation, remaining, _ = lim.try_reserve("1.2.3.4")
            self.assertIsNotNone(reservation)
            self.assertEqual(remaining, 4 - index)
            reservation.record_model_call()
            reservation.finalize()
        denied, remaining, reason = lim.try_reserve("1.2.3.4")
        self.assertIsNone(denied)
        self.assertEqual(remaining, 0)
        self.assertEqual(reason, "per_ip")

        other, _, _ = lim.try_reserve("5.6.7.8")
        self.assertIsNotNone(other)

        day["value"] = "2026-12-31"
        next_day, remaining, _ = lim.try_reserve("1.2.3.4")
        self.assertIsNotNone(next_day)
        self.assertEqual(remaining, 4)

    def test_compare_reserves_two_and_refunds_unused_calls(self):
        lim = DailyModelCallLimiter(limit=5)
        first, remaining, _ = lim.try_reserve("1.2.3.4", 2)
        self.assertIsNotNone(first)
        self.assertEqual(remaining, 3)
        second, remaining, _ = lim.try_reserve("1.2.3.4", 2)
        self.assertIsNotNone(second)
        self.assertEqual(remaining, 1)
        denied, remaining, reason = lim.try_reserve("1.2.3.4", 2)
        self.assertIsNone(denied)
        self.assertEqual(remaining, 1)
        self.assertEqual(reason, "per_ip")

        first.finalize()
        # No model calls were recorded, so both reserved calls were refunded.
        self.assertEqual(lim.remaining("1.2.3.4"), 3)

    def test_record_model_call_marks_one_call_in_scope(self):
        lim = DailyModelCallLimiter(limit=5)
        reservation, _, _ = lim.try_reserve("1.2.3.4", 2)
        with reservation_scope(reservation):
            record_model_call()
        reservation.finalize()
        self.assertEqual(lim.remaining("1.2.3.4"), 4)

    def test_global_daily_cap_blocks_all_visitors(self):
        day = {"value": "2026-12-30"}
        lim = DailyModelCallLimiter(
            limit=5, global_limit=3, today_fn=lambda: day["value"]
        )
        # First visitor uses 3 global calls.
        first, _, _ = lim.try_reserve("1.2.3.4", 3)
        self.assertIsNotNone(first)
        for _ in range(3):
            first.record_model_call()
        first.finalize()
        # Second visitor cannot reserve even one call: global cap reached.
        denied, _, reason = lim.try_reserve("5.6.7.8", 1)
        self.assertIsNone(denied)
        self.assertEqual(reason, "global")
        self.assertEqual(lim.global_remaining(), 0)
        # Next day resets the global cap too.
        day["value"] = "2026-12-31"
        allowed, _, _ = lim.try_reserve("5.6.7.8", 1)
        self.assertIsNotNone(allowed)


class EndpointLimitTests(unittest.TestCase):
    def setUp(self):
        limiter.reset()
        self.client = TestClient(main_module.app)
        self.answer_patch = mock.patch(
            "backend.main.answer_repo", return_value=answer_payload()
        )
        self.compare_patch = mock.patch(
            "backend.main.compare_repo", return_value=compare_payload()
        )

    def tearDown(self):
        limiter.reset()

    def _headers(self, ip):
        return {"CF-Connecting-IP": ip}

    def test_sixth_single_call_is_rejected_and_saved_demos_are_free(self):
        ip = "203.0.113.10"
        with self.answer_patch:
            for _ in range(5):
                response = self.client.post(
                    "/api/repo/answer",
                    json={
                        "repo_url": "https://github.com/acme/demo",
                        "question": "where?",
                    },
                    headers=self._headers(ip),
                )
                self.assertEqual(response.status_code, 200)
            limited = self.client.post(
                "/api/repo/answer",
                json={
                    "repo_url": "https://github.com/acme/demo",
                    "question": "where?",
                },
                headers=self._headers(ip),
            )
            self.assertEqual(limited.status_code, 429)
            detail = limited.json()["detail"]
            self.assertIn("Daily limit", detail)
            self.assertIn("5", detail)
            self.assertIn("Saved demos are free", detail)

            demos = self.client.get(
                "/api/repo/compare/demos", headers=self._headers(ip)
            )
            self.assertEqual(demos.status_code, 200)
            self.assertEqual(len(demos.json()["demos"]), 3)

            # X-Forwarded-For is never trusted: the visitor stays keyed on ip.
            other_ip = self.client.post(
                "/api/repo/answer",
                json={
                    "repo_url": "https://github.com/acme/demo",
                    "question": "where?",
                },
                headers={"X-Forwarded-For": "9.9.9.9", **self._headers(ip)},
            )
            self.assertEqual(other_ip.status_code, 429)

        stream_limited = self.client.post(
            "/api/repo/compare/stream",
            json={
                "repo_url": "https://github.com/acme/demo",
                "question": "where?",
            },
            headers=self._headers(ip),
        )
        self.assertEqual(stream_limited.status_code, 429)
        self.assertIn("compare mode uses 2", stream_limited.json()["detail"])

    def test_compare_uses_two_calls_and_rejects_when_only_one_left(self):
        ip = "203.0.113.20"
        with self.compare_patch, self.answer_patch:
            for _ in range(2):
                response = self.client.post(
                    "/api/repo/compare",
                    json={
                        "repo_url": "https://github.com/acme/demo",
                        "question": "where?",
                    },
                    headers=self._headers(ip),
                )
                self.assertEqual(response.status_code, 200)
            blocked = self.client.post(
                "/api/repo/compare",
                json={
                    "repo_url": "https://github.com/acme/demo",
                    "question": "where?",
                },
                headers=self._headers(ip),
            )
            self.assertEqual(blocked.status_code, 429)
            detail = blocked.json()["detail"]
            self.assertIn("compare mode uses 2", detail)
            self.assertIn("1 of 5", detail)

            single = self.client.post(
                "/api/repo/answer",
                json={
                    "repo_url": "https://github.com/acme/demo",
                    "question": "where?",
                },
                headers=self._headers(ip),
            )
            self.assertEqual(single.status_code, 200)
            exhausted = self.client.post(
                "/api/repo/answer",
                json={
                    "repo_url": "https://github.com/acme/demo",
                    "question": "where?",
                },
                headers=self._headers(ip),
            )
            self.assertEqual(exhausted.status_code, 429)

    def test_quota_endpoint_reports_used_limit_and_remaining_per_visitor(self):
        ip = "203.0.113.40"
        with self.compare_patch:
            response = self.client.post(
                "/api/repo/compare",
                json={
                    "repo_url": "https://github.com/acme/demo",
                    "question": "where?",
                },
                headers=self._headers(ip),
            )
            self.assertEqual(response.status_code, 200)

        quota = self.client.get("/api/repo/quota", headers=self._headers(ip))
        self.assertEqual(quota.status_code, 200)
        self.assertEqual(
            quota.json(),
            {
                "used": 2,
                "limit": DAILY_MODEL_CALL_LIMIT,
                "remaining": DAILY_MODEL_CALL_LIMIT - 2,
            },
        )

        other = self.client.get(
            "/api/repo/quota", headers=self._headers("203.0.113.41")
        )
        self.assertEqual(other.status_code, 200)
        self.assertEqual(
            other.json(),
            {"used": 0, "limit": DAILY_MODEL_CALL_LIMIT, "remaining": DAILY_MODEL_CALL_LIMIT},
        )

    def test_quota_endpoint_uses_trusted_visitor_ip_and_no_extra_fields(self):
        ip = "203.0.113.42"
        with self.compare_patch:
            response = self.client.post(
                "/api/repo/compare",
                json={
                    "repo_url": "https://github.com/acme/demo",
                    "question": "where?",
                },
                headers={"CF-Connecting-IP": ip, "X-Forwarded-For": "9.9.9.9"},
            )
            self.assertEqual(response.status_code, 200)

        quota = self.client.get(
            "/api/repo/quota",
            headers={"CF-Connecting-IP": ip, "X-Forwarded-For": "8.8.8.8"},
        )
        self.assertEqual(quota.status_code, 200)
        self.assertEqual(
            quota.json(),
            {
                "used": 2,
                "limit": DAILY_MODEL_CALL_LIMIT,
                "remaining": DAILY_MODEL_CALL_LIMIT - 2,
            },
        )
        self.assertEqual(set(quota.json()), {"used", "limit", "remaining"})

        spoofed = self.client.get(
            "/api/repo/quota", headers={"X-Forwarded-For": ip}
        )
        self.assertEqual(spoofed.status_code, 200)
        self.assertEqual(spoofed.json()["used"], 0)

    def test_bad_link_does_not_spend_a_model_call(self):
        ip = "203.0.113.30"
        with mock.patch(
            "backend.main.answer_repo",
            side_effect=InvalidRepoUrl("Bad link: use https://github.com/owner/repo."),
        ):
            response = self.client.post(
                "/api/repo/answer",
                json={"repo_url": "https://gitlab.com/a/b", "question": "where?"},
                headers=self._headers(ip),
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Bad link", response.json()["detail"])
        self.assertEqual(limiter.remaining(ip), 5)


class ClearErrorMessageTests(unittest.TestCase):
    def test_bad_link_message(self):
        with self.assertRaises(InvalidRepoUrl) as context:
            parse_repo_url("https://gitlab.com/pallets/flask")
        self.assertIn("Bad link", str(context.exception))
        self.assertIn("github.com", str(context.exception))

    def test_private_repo_message(self):
        meta = {"size": 10, "private": True, "default_branch": "main"}
        fetcher = lambda url: meta  # noqa: E731
        with self.assertRaises(RepoNotFound) as context:
            list_repo_files("https://github.com/acme/private", fetch_json=fetcher)
        message = str(context.exception).lower()
        self.assertIn("private", message)
        self.assertIn("public", message)

    def test_too_large_repo_messages(self):
        meta = {
            "size": MAX_REPO_SIZE_KB + 1,
            "private": False,
            "default_branch": "main",
        }
        with self.assertRaises(RepoTooLarge) as context:
            list_repo_files(
                "https://github.com/acme/big", fetch_json=lambda url: meta
            )
        self.assertIn("too large", str(context.exception).lower())
        self.assertIn("smaller", str(context.exception).lower())

        tiny_meta = {"size": 10, "private": False, "default_branch": "main"}
        responses = {
            "https://api.github.com/repos/acme/big": tiny_meta,
            "https://api.github.com/repos/acme/big/git/trees/main?recursive=1": {
                "truncated": True,
                "tree": [],
            },
        }
        with self.assertRaises(TooManyFiles) as context:
            list_repo_files(
                "https://github.com/acme/big", fetch_json=lambda url: responses[url]
            )
        self.assertIn("files", str(context.exception).lower())
        self.assertIn("smaller", str(context.exception).lower())


if __name__ == "__main__":
    unittest.main()
