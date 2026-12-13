"""Can the score tell a repository's own changes from another project's?

    python scripts/evaluate.py path/to/repo path/to/another [more ...]

There are no labelled "unusual" pull requests to test against, so this uses a proxy:
changes taken from the other repositories stand in for unusual ones. For each repository,
a baseline is learned from older commits, then each later commit is scored next to a
foreign change of similar size. AUC is the chance that the foreign one ranks as more
unusual: 0.5 is guessing, 1.0 is always right.

The "content only" columns repeat this with file names and hunk headers removed, so that
paths alone cannot give a foreign change away.
"""

import argparse
import random
from pathlib import Path

from pr_drift import history
from pr_drift.detector import PRDriftDetector
from pr_drift.filters import filter_diff

BASELINE = 300
TESTED = 150


def content_only(diff: bytes) -> bytes:
    return b"".join(
        line
        for line in diff.splitlines(keepends=True)
        if line[:1] in (b"+", b"-", b" ") and not line.startswith((b"+++ ", b"--- "))
    )


def load(repo: str) -> list[bytes]:
    """The newest changes of a repository, oldest first, skipping empty ones."""
    past = history.history(repo, "HEAD", BASELINE + TESTED + 100)
    diffs = [filter_diff(diff) for commit, diff in past if not commit.is_branch_merge]
    return [d for d in diffs if content_only(d)][-(BASELINE + TESTED) :]


def auc(own: list[float], foreign: list[float]) -> float:
    wins = sum((f > o) + 0.5 * (f == o) for o in own for f in foreign)
    return wins / (len(own) * len(foreign))


def evaluate(own: list[bytes], pool: list[bytes], seed: int = 0) -> tuple[float, float, int]:
    """AUC of the score, AUC of diff size alone, and the number of pairs tested."""
    detector = PRDriftDetector()
    for diff in own[:-TESTED]:
        detector.learn(diff)
    detector.refresh()

    rng = random.Random(seed)
    unused = sorted(pool, key=len)
    own_scores, foreign_scores, own_sizes, foreign_sizes = [], [], [], []
    for diff in own[-TESTED:]:
        # A random pick among the closest sizes, so that size cannot separate the two.
        closest = sorted(range(len(unused)), key=lambda i: abs(len(unused[i]) - len(diff)))[:5]
        foreign = unused.pop(rng.choice(closest))
        own_scores.append(detector.score(diff))
        foreign_scores.append(detector.score(foreign))
        own_sizes.append(len(diff))
        foreign_sizes.append(len(foreign))
        detector.learn(diff)
    return auc(own_scores, foreign_scores), auc(own_sizes, foreign_sizes), len(own_scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repos", nargs="+", help="paths of two or more git repositories")
    args = parser.parse_args()
    if len(args.repos) < 2:
        parser.error("need at least two repositories")

    corpora = {Path(repo).resolve().name: load(repo) for repo in args.repos}

    print("| repository | tested | AUC | AUC, content only | AUC of size alone |")
    print("|---|---|---|---|---|")
    for name, own in corpora.items():
        pool = [d for other, diffs in corpora.items() if other != name for d in diffs]
        score, size, tested = evaluate(own, pool)
        bare, _, _ = evaluate([content_only(d) for d in own], [content_only(d) for d in pool])
        print(f"| {name} | {tested} | {score:.2f} | {bare:.2f} | {size:.2f} |")


if __name__ == "__main__":
    main()
