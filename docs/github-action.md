# GitHub Action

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
