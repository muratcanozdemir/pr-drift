# Evaluation

There is no labelled set of "unusual" pull requests, so these results use a proxy and one
manual look. Read them as evidence that the score carries a signal, not that it finds
problems.

## Telling own changes from foreign ones

Changes from other repositories stand in for unusual ones. For each repository, a baseline
is learned from 300 older commits. Each of the next 150 commits is then scored next to a
foreign change of similar size. AUC is the chance that the foreign change ranks as more
unusual: 0.5 is guessing, 1.0 is always right.

| repository | commit | AUC | AUC, content only | AUC of size alone |
|---|---|---|---|---|
| pallets/click | `656c391` | 0.94 | 0.94 | 0.50 |
| pallets/flask | `49943b5` | 0.90 | 0.90 | 0.50 |
| psf/requests | `76dfda3` | 0.98 | 0.96 | 0.50 |
| expressjs/express | `43fca52` | 0.99 | 0.98 | 0.50 |
| BurntSushi/ripgrep | `3e85c6c` | 0.97 | 0.98 | 0.50 |

"Content only" removes file names and hunk headers, so paths alone cannot give a foreign
change away. The separation barely changes without them.

To reproduce, clone the repositories, check out the commits above and run:

```bash
python scripts/evaluate.py click flask requests express ripgrep
```

**This is the easy case.** Code from another project is far more alien than most changes
anyone would want to catch. It says nothing about spotting an odd change written in the
repository's own language and style.

## What ranks highest within a repository

The six highest scores among the last 150 changes of click, flask and requests were mostly
large documentation rewrites, new assets or pages, new kinds of configuration (a release
workflow, a policy file), and some ordinary features and small fixes. That matches "content
the repository has not seen lately". It does not match "risky".

## Size still matters somewhat

Dividing by the size without history does not remove the effect of size completely. The
rank correlation between score and diff size was 0.42 (click), 0.43 (flask) and 0.22
(requests), so larger changes tend to score a little higher.

## Not tested

- Whether high scores predict defects, reverts, security problems or longer reviews.
- Whether ignoring lockfiles and generated files improves results.
- Other window sizes, compression levels or history lengths.

So treat the Action's percentile as a prompt to look, and be wary of failing a build on it.
