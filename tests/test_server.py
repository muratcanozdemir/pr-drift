import hashlib
import hmac
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from unittest.mock import MagicMock, patch

from pr_drift.server import Handler, handle_webhook, verify_signature


class TestHandleWebhook(unittest.TestCase):
    def setUp(self):
        self.detector = MagicMock()
        self.detector.observe.return_value = {"score": 0.5, "z_score": 1.0}
        self.store = MagicMock()

        self.payload = {
            "action": "opened",
            "pull_request": {"number": 7},
            "repository": {"owner": {"login": "acme"}, "name": "widgets"},
        }

    def test_ignores_non_opened_actions(self):
        payload = {**self.payload, "action": "closed"}
        result = handle_webhook(payload, self.detector, self.store, token="t")

        self.assertIsNone(result)
        self.detector.observe.assert_not_called()
        self.store.record.assert_not_called()

    @patch("pr_drift.server.fetch_pr_diff")
    def test_scores_and_records_opened_pr(self, mock_fetch):
        mock_fetch.return_value = b"diff --git a/f b/f\n+x"

        result = handle_webhook(self.payload, self.detector, self.store, token="tok")

        mock_fetch.assert_called_once_with("acme", "widgets", 7, token="tok")
        self.detector.observe.assert_called_once_with(b"diff --git a/f b/f\n+x")
        self.store.record.assert_called_once_with(
            owner="acme",
            repo="widgets",
            pr_number=7,
            diff_bytes=len(b"diff --git a/f b/f\n+x"),
            score=0.5,
            z_score=1.0,
            diff=b"diff --git a/f b/f\n+x",
        )
        self.assertEqual(result, {"score": 0.5, "z_score": 1.0})


class TestVerifySignature(unittest.TestCase):
    # Example values from GitHub's webhook validation documentation.
    secret = "It's a Secret to Everybody"
    body = b"Hello, World!"
    header = "sha256=757107ea0eb2509fc211221cce984b8a37570b6d7586c22c46f4379c8b043e17"

    def test_accepts_valid_signature(self):
        self.assertTrue(verify_signature(self.secret, self.body, self.header))

    def test_rejects_bad_requests(self):
        self.assertFalse(verify_signature(self.secret, b"tampered", self.header))
        self.assertFalse(verify_signature("wrong", self.body, self.header))
        self.assertFalse(verify_signature(self.secret, self.body, None))
        self.assertFalse(verify_signature("", self.body, self.header))


class TestHandler(unittest.TestCase):
    def setUp(self):
        Handler.secret = "s"
        Handler.detector = MagicMock()
        Handler.store = MagicMock()
        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def post(self, body, headers):
        conn = HTTPConnection(*self.httpd.server_address, timeout=5)
        conn.request("POST", "/", body, headers)
        status = conn.getresponse().status
        conn.close()
        return status

    def test_status_codes(self):
        body = b'{"action": "closed"}'
        signature = "sha256=" + hmac.new(b"s", body, hashlib.sha256).hexdigest()

        self.assertEqual(self.post(body, {}), 401)
        self.assertEqual(self.post(body, {"X-Hub-Signature-256": signature}), 200)

    def test_accepts_unsigned_requests_without_secret(self):
        Handler.secret = ""
        self.assertEqual(self.post(b'{"action": "closed"}', {}), 200)


if __name__ == "__main__":
    unittest.main()
