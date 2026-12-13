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

All inputs and outputs: [GitHub Action docs](https://muratcanozdemir.github.io/pr-drift/github-action/).

---

## How it works

Each change is compressed twice: alone, and with the repository's recent diffs as a zstd
prefix. The ratio is the score. Lower means more familiar; about 1.0 means the history did
not help.

It measures statistical novelty, not quality or risk. It only says "this is weird", not
"this is wrong". In a proxy test it told a repository's own changes from another project's
(AUC 0.90–0.99), which is the easy case; whether it finds risky changes is
[untested](https://muratcanozdemir.github.io/pr-drift/evaluation/).

---

## Documentation

Published at <https://muratcanozdemir.github.io/pr-drift/>.

* [Installation](https://muratcanozdemir.github.io/pr-drift/installation/)
* [Command line](https://muratcanozdemir.github.io/pr-drift/usage/)
* [GitHub Action](https://muratcanozdemir.github.io/pr-drift/github-action/)
* [Webhook server](https://muratcanozdemir.github.io/pr-drift/webhook/)
* [How it works](https://muratcanozdemir.github.io/pr-drift/how-it-works/)
* [Contributing](https://muratcanozdemir.github.io/pr-drift/contributing/)

---

## License

MIT. Use it, fork it, delete it.

If it works, you don't need this repo anymore.
