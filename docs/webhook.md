# Webhook server

Minimal HTTP service for a GitHub webhook. It scores pull requests when they are opened.

```bash
export GITHUB_WEBHOOK_SECRET=...   # optional: the secret set on the webhook
export GITHUB_TOKEN=...            # used to fetch PR diffs
pr-drift serve                     # options: --host, --port (8000), --db
```

Configure the webhook for "Pull requests" events with content type `application/json`.
With the secret set, requests without a valid `X-Hub-Signature-256` are rejected. Without
it, the server accepts any request, so anyone who can reach it can make it fetch PRs with
your token and skew the baseline. Leave it unset only on a trusted network. The server
speaks plain HTTP, so put it behind a TLS proxy if it is exposed.

All repositories that send to one server share one baseline.

Limits:

* `GITHUB_TOKEN` needs read access to the pull requests. Without it, only public
  repositories work, within GitHub's low rate limit for anonymous requests.
* Only the `opened` action is scored. Pushes to an open PR and reopened PRs are ignored.
* Results go to the server's log and database only. Nothing is posted back to the PR.
* Requests are handled one at a time.
* GitHub refuses to render very large diffs. Those requests fail with HTTP 500.

## Storage

SQLite database (`pr_drift.db`) with one row per scored PR: repository, PR number,
size, score, z-score and the raw diff. The server reloads its baseline from it on start.

The database therefore contains your source code. Protect it accordingly.
