# PR Drift

**Unsupervised pull request drift detection using compression.**

This project implements a zero-dependency, unsupervised detector that models a GitHub repository as a statistical object. Instead of classifying PRs, it measures how much a new PR deviates from the historical distribution of changes using **zstd compression entropy**.

No embeddings. No training. No labels. No ML stack.

Only:

* Git diffs
* Compression
* Statistics

---

## Quick start

Needs Python 3.14 and git.

```bash
uv tool install git+https://github.com/muratcanozdemir/pr-drift   # or pip install

cd /path/to/repo
pr-drift score --base main          # how unusual is the current branch?
pr-drift replay --limit 100         # scores for the last 100 changes
```

`score` prints the score, its percentile and z-score among past changes, and the number of
past scores it was compared with. Add `--json` for machine-readable output. The baseline is
rebuilt from the last 500 first-parent commits of `--base` on each run (`--history`).

Lockfiles and generated files (`package-lock.json`, `uv.lock`, `go.sum`, `*.min.js`,
`vendor/`, ...; see [`filters.py`](https://github.com/muratcanozdemir/pr-drift/blob/main/src/pr_drift/filters.py))
are left out of both the baseline and the scored change. Add patterns with `--ignore 'docs/'`,
or keep everything with `--no-default-ignore`. A change that touches only ignored files
scores 0.000.

---

## GitHub Action

```yaml
name: PR drift
on: pull_request

permissions:
  contents: read
  pull-requests: write # only for comment: true

jobs:
  drift:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0 # the baseline is the git history

      - uses: muratcanozdemir/pr-drift@main
        with:
          comment: true
```

The result is written to the job summary. No server or database is needed.

| Input | Default | |
|---|---|---|
| `base`, `head` | the pull request's | what to compare |
| `history` | `500` | past commits to learn from |
| `ignore` | | extra file patterns, one per line |
| `default-ignore` | `true` | leave out lockfiles and generated files |
| `comment` | `false` | post or update a pull request comment |
| `fail-above-percentile` | | fail the step above this percentile |
| `repository-path` | `.` | where the repository is checked out |
| `github-token` | `github.token` | used for the comment |

Outputs: `score`, `percentile`, `z-score`, `reference-size`.

Pull requests from forks get a read-only token, so no comment is posted for them; the job
summary still is.

---

## Idea

Given a corpus of historical PR diffs:

```
D = {d1, d2, ..., dn}
```

We treat each diff as a string and define its *information content* as:

```
I(d) = compressed_size(d)
```

For a new PR `d_new`, we compare:

```
score = I(d_new | D) / I(d_new)
```

where `I(d_new | D)` is the compressed size of `d_new` using the history as a zstd dictionary.
Dividing by the size without history removes much of the effect of diff size and content type.

This approximates:

> How surprising is this change relative to the past?

Lower means more familiar; about 1.0 means the history did not help.
The detector reports the score and its z-score; choosing a threshold is up to the caller.

A score of 0.000 means "not scored": there was no baseline yet, or the diff was empty.

---

## Why This Works

Compression algorithms approximate Kolmogorov complexity.

zstd in particular learns byte-level structure:

* file formats
* naming conventions
* diff patterns
* code style
* refactor signatures

If a PR is *structurally alien*, it compresses poorly relative to baseline.

This gives you:

* anomaly detection
* without features
* without models
* without labels

---

## Requirements

* Python **3.14+** (mandatory)
* No third-party dependencies

This relies on:

```python
import compression.zstd
```

If your Python doesn't have this, the project is invalid.

---

## Project Structure

```
pr-drift/
├── src/pr_drift/
│   ├── action.py
│   ├── cli.py
│   ├── detector.py
│   ├── filters.py
│   ├── github.py
│   ├── history.py
│   ├── scoring.py
│   ├── server.py
│   └── storage.py
├── scripts/
│   ├── evaluate.py
│   └── inspect.sql
├── tests/
└── pyproject.toml
```

---

## Core Components

### detector.py

Pure logic. No I/O.

* Maintains a rolling baseline of diffs (5 MB by default), used as a zstd prefix
  with long-distance matching so that all of it stays visible
* Computes the score for each new diff
* Emits z-scores, relative to all scores so far
* Refreshes the baseline every 10 diffs, so the most recent few may not be in it yet

This is the entire "model".

```python
from pr_drift.detector import PRDriftDetector

detector = PRDriftDetector(window_bytes=5_000_000, rebuild_every=10, level=3)
detector.learn(old_diff)            # add to the baseline without scoring
metrics = detector.observe(diff)    # score, then add to the baseline
metrics["score"], metrics["z_score"], metrics["history_mb"]
```

Diffs are `bytes`.

---

### storage.py

SQLite database (`pr_drift.db`) with one row per scored PR: repository, PR number,
size, score, z-score and the raw diff. The server reloads its baseline from it on start.

The database therefore contains your source code. Protect it accordingly.

---

### server.py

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

---

### replay

`pr-drift replay` is the offline evaluation tool. It replays the first-parent history in
chronological order and prints a score for each commit. Branch merges (`Merge branch ...`)
are added to the baseline but not scored.

```
$ pr-drift replay --limit 3
46df57df84 score=0.000 z=0.00  fix: make drift scoring and replay work on real history (#6)
e2a775116f score=0.727 z=0.00  docs: refresh README to match the code
366b32e7eb score=0.874 z=0.00  ci: run CI on pull requests against any branch
```

To replay chosen commits instead, pass `--pr-list prs.json`, oldest first:

```json
[{"pr": 101, "merge_commit": "a3f9e2c"}]
```

Results are stored only with `--db out.db`, and are appended, so delete the file before
replaying the same history again.

The z-score stays 0.00 until more than 30 diffs have been scored. Ranking by score is
likely more useful than a fixed z-score threshold.

---

## What This Is Not

This is not:

* a classifier
* a recommender
* a risk model
* a code quality tool

It does **one thing only**:

> Measures statistical novelty of diffs.

Everything else must be built on top.

---

## Failure Modes

This approach breaks if:

* history is too small
* repo undergoes total rewrite
* diffs are minified or obfuscated
* content is already random

It also cannot distinguish:

* good novelty vs bad novelty
* innovation vs sabotage

It only says:

> "This is weird."
> Not: "This is wrong."

---

## Scientific Status

This is closely related to:

* Minimum Description Length
* Normalized Compression Distance
* Information-theoretic anomaly detection

There is no training phase: the baseline is just the recent diffs themselves.

The free parameters are:

* window size
* baseline refresh interval
* zstd compression level
* z-score threshold, if you apply one

These are falsifiable and measurable. In a proxy test on five repositories the score told
their own changes from another project's (AUC 0.90–0.99), which is the easy case. Whether it
finds risky changes is untested. See the
[evaluation](https://github.com/muratcanozdemir/pr-drift/blob/main/docs/evaluation.md).

---

## Deployment Philosophy

The detector and replay should run:

* inside CI
* on air-gapped networks
* without GPUs
* without internet
* without vendor APIs

The webhook server is the exception: it fetches each diff from the GitHub API.

If you add:

* embeddings
* LLMs
* vector DBs

You have destroyed the point of the project.

---

## Development

The project uses [uv](https://docs.astral.sh/uv/) with the hatchling build backend.

```bash
uv sync
uv run ruff check .
uv run pytest
uv build
```

---

## License

MIT. Use it, fork it, delete it.

If it works, you don't need this repo anymore.
