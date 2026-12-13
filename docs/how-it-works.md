# How it works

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

## Why this works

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

## The detector

The detector is pure logic with no I/O.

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

## What this is not

This is not:

* a classifier
* a recommender
* a risk model
* a code quality tool

It does **one thing only**:

> Measures statistical novelty of diffs.

Everything else must be built on top.

## Failure modes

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

## Scientific status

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
[evaluation](evaluation.md).

## Deployment philosophy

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
