import argparse
import hashlib
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

from pr_drift.detector import PRDriftDetector
from pr_drift.filters import DEFAULT_IGNORE, filter_diff, patterns
from pr_drift.filters import add_arguments as add_ignore_arguments
from pr_drift.github import fetch_pr_diff
from pr_drift.storage import Storage

MAX_BODY_BYTES = 25 * 1024 * 1024  # GitHub caps webhook payloads at 25 MB


def verify_signature(secret: str, body: bytes, header: str | None) -> bool:
    """Check GitHub's X-Hub-Signature-256 header against the raw request body."""
    if not secret or not header:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.encode())


def handle_webhook(
    payload: dict,
    detector: PRDriftDetector,
    store: Storage,
    token: str,
    ignore: tuple[str, ...] = DEFAULT_IGNORE,
) -> dict | None:
    """Score an incoming PR webhook payload. Returns metrics, or None if ignored."""
    if payload.get("action") != "opened":
        return None

    pr = payload["pull_request"]
    owner = payload["repository"]["owner"]["login"]
    repo = payload["repository"]["name"]
    pr_number = pr["number"]

    diff = filter_diff(fetch_pr_diff(owner, repo, pr_number, token=token), ignore)
    metrics = detector.observe(diff)

    store.record(
        owner=owner,
        repo=repo,
        pr_number=pr_number,
        diff_bytes=len(diff),
        score=metrics["score"],
        z_score=metrics["z_score"],
        diff=diff,
    )

    return metrics


class Handler(BaseHTTPRequestHandler):
    detector: PRDriftDetector = None
    store: Storage = None
    secret: str = ""
    ignore: tuple[str, ...] = DEFAULT_IGNORE
    timeout = 10  # drop clients that stall mid-request

    def _reply(self, status: int):
        self.send_response(status)
        self.end_headers()

    def do_POST(self):
        try:
            length = int(self.headers["Content-Length"])
        except (TypeError, ValueError):
            return self._reply(400)
        if not 0 <= length <= MAX_BODY_BYTES:
            return self._reply(413)

        body = self.rfile.read(length)
        signature = self.headers.get("X-Hub-Signature-256")
        if self.secret and not verify_signature(self.secret, body, signature):
            return self._reply(401)

        try:
            payload = json.loads(body)
        except ValueError:
            return self._reply(400)

        token = os.environ.get("GITHUB_TOKEN", "")

        try:
            metrics = handle_webhook(payload, self.detector, self.store, token, self.ignore)
        except Exception as exc:  # noqa: BLE001 - handler boundary must always respond, never crash the thread
            print("error handling webhook:", exc)
            return self._reply(500)

        if metrics is not None:
            print("PR", payload["pull_request"]["number"], metrics)

        self._reply(200)


def add_arguments(parser: argparse.ArgumentParser):
    parser.add_argument("--host", default="", help="address to bind (default: all interfaces)")
    parser.add_argument("--port", type=int, default=8000, help="port (default: 8000)")
    parser.add_argument("--db", default="pr_drift.db", help="SQLite database (default: pr_drift.db)")
    add_ignore_arguments(parser)


def run(args: argparse.Namespace):
    Handler.secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
    if not Handler.secret:
        print(
            "warning: GITHUB_WEBHOOK_SECRET is not set; accepting unsigned requests "
            f"from anyone who can reach port {args.port}.",
            file=sys.stderr,
        )
    Handler.ignore = patterns(args)
    Handler.detector = PRDriftDetector()
    Handler.store = Storage(args.db)
    Handler.detector.restore(*Handler.store.load(Handler.detector.window_bytes))
    HTTPServer((args.host, args.port), Handler).serve_forever()


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="PR drift webhook server.")
    add_arguments(parser)
    run(parser.parse_args(argv))


if __name__ == "__main__":
    main()
