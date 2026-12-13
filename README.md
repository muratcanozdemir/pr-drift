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
git clone https://github.com/muratcanozdemir/pr-drift
cd pr-drift
pip install -e .

# one entry per first-parent commit of the target repository, oldest first
git -C /path/to/repo log --first-parent --reverse --format=%H \
  | tail -n +2 \
  | awk 'BEGIN {printf "["}
         {printf "%s{\"pr\": %d, \"merge_commit\": \"%s\"}", (NR > 1 ? "," : ""), NR, $1}
         END {print "]"}' > prs.json

python scripts/replay.py --repo /path/to/repo --pr-list prs.json
```

The `pr` values generated this way are sequence numbers, not GitHub PR numbers.
`tail` drops the root commit, which has no parent to diff against.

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
│   ├── detector.py
│   ├── github.py
│   ├── storage.py
│   └── server.py
├── scripts/
│   └── replay.py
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
export GITHUB_TOKEN=...            # required: used to fetch PR diffs
python -m pr_drift.server          # listens on port 8000
```

Configure the webhook for "Pull requests" events with content type `application/json`.
With the secret set, requests without a valid `X-Hub-Signature-256` are rejected. Without
it, the server accepts any request, so anyone who can reach it can make it fetch PRs with
your token and skew the baseline. Leave it unset only on a trusted network. The server
speaks plain HTTP, so put it behind a TLS proxy if it is exposed.

All repositories that send to one server share one baseline.

Limits:

* `GITHUB_TOKEN` needs read access to the pull requests. Without it, every fetch fails,
  including for public repositories.
* Only the `opened` action is scored. Pushes to an open PR and reopened PRs are ignored.
* Results go to the server's log and database only. Nothing is posted back to the PR.
* Requests are handled one at a time, on a fixed port, and `pr_drift.db` is created in the
  working directory.
* GitHub refuses to render very large diffs. Those requests fail with HTTP 500.

---

### replay.py

Offline evaluation tool. Replays merge or squash commits in chronological order and
prints a score for each. Branch merges (`Merge branch ...`) are added to the baseline
but not scored. It lives in the repository and is not part of the installed package.

Options: `--repo` (required), `--pr-list` (default `pr_list.json`) and `--db`
(default `replay.db`). Results are appended to the database, so delete it before
replaying the same history again.

---

## Example

`prs.json` lists commits, oldest first:

```json
[{"pr": 101, "merge_commit": "a3f9e2c"}]
```

Output, from replaying this repository:

```
PR    1 score=0.000 z=0.00
PR    2 score=0.631 z=0.00
PR    3 score=0.657 z=0.00
```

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

These are falsifiable and measurable. No benchmark against labelled PRs exists yet.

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

```bash
pip install -e ".[dev]"
ruff check .
pytest
```

---

## License

MIT. Use it, fork it, delete it.

If it works, you don't need this repo anymore.
