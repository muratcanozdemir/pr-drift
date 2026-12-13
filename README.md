# PR Drift

**Unsupervised pull request drift detection using compression.**

This project implements a zero-dependency, unsupervised detector that models a GitHub repository as a statistical object. Instead of classifying PRs, it measures how much a new PR deviates from the historical distribution of changes using **zstd compression entropy**.

No embeddings. No training. No labels. No ML stack.

Only:

* Git diffs
* Compression
* Statistics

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
* Emits z-scores

This is the entire "model".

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
python -m pr_drift.server          # listens on port 8000
```

Configure the webhook for "Pull requests" events with content type `application/json`.
With the secret set, requests without a valid `X-Hub-Signature-256` are rejected. Without
it, the server accepts any request, so anyone who can reach it can make it fetch PRs with
your token and skew the baseline. Leave it unset only on a trusted network. The server
speaks plain HTTP, so put it behind a TLS proxy if it is exposed.

All repositories that send to one server share one baseline.

---

### replay.py

Offline evaluation tool. Replays merge or squash commits in chronological order and
prints a score for each. Branch merges (`Merge branch ...`) are added to the baseline
but not scored.

---

## Example

```bash
pip install -e .
python scripts/replay.py --repo ./my-repo --pr-list prs.json
```

`prs.json` lists commits, oldest first:

```json
[{"pr": 101, "merge_commit": "a3f9e2c"}]
```

Output:

```
PR  101 score=0.412 z=0.00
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

This is equivalent to:

* Minimum Description Length
* Normalized Compression Distance
* Information-theoretic anomaly detection

There is no learning phase.

The only free parameters are:

* window size
* z-score threshold

These are falsifiable and measurable.

---

## Deployment Philosophy

This should run:

* inside CI
* on air-gapped networks
* without GPUs
* without internet
* without vendor APIs

If you add:

* embeddings
* LLMs
* vector DBs

You have destroyed the point of the project.

---

## License

MIT. Use it, fork it, delete it.

If it works, you don't need this repo anymore.
