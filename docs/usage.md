# Command line

## score

```bash
cd /path/to/repo
pr-drift score --base main          # how unusual is the current branch?
```

`score` prints the score, its percentile and z-score among past changes, and the number of
past scores it was compared with. Add `--json` for machine-readable output. The baseline is
rebuilt from the last 500 first-parent commits of `--base` on each run (`--history`).

Lockfiles and generated files (`package-lock.json`, `uv.lock`, `go.sum`, `*.min.js`,
`vendor/`, ...; see [`filters.py`](https://github.com/muratcanozdemir/pr-drift/blob/main/src/pr_drift/filters.py))
are left out of both the baseline and the scored change. Add patterns with `--ignore 'docs/'`,
or keep everything with `--no-default-ignore`. A change that touches only ignored files
scores 0.000.

A score of 0.000 means "not scored": there is no history yet, or nothing left to compare.

## replay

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
