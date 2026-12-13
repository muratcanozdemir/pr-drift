"""Score one change against the history of a repository."""

from dataclasses import asdict, dataclass
from statistics import mean, stdev

from pr_drift import history
from pr_drift.detector import PRDriftDetector
from pr_drift.filters import DEFAULT_IGNORE, filter_diff

# The first scores are taken against a very small baseline and run high.
WARMUP = 30
# Fewer reference scores than this say nothing useful about rank.
MIN_REFERENCE = 10
# The z-score needs more reference scores than the percentile.
MIN_FOR_Z = 30


@dataclass(frozen=True)
class Result:
    score: float
    percentile: float | None
    z_score: float | None
    reference_size: int
    diff_bytes: int

    def as_dict(self) -> dict:
        return asdict(self)


def rank(score: float, reference: list[float]) -> tuple[float | None, float | None]:
    """Percentile and z-score of a score among earlier ones, or None if too few."""
    percentile = z_score = None
    if len(reference) >= MIN_REFERENCE:
        percentile = 100 * sum(r < score for r in reference) / len(reference)
    if len(reference) >= MIN_FOR_Z and (sigma := stdev(reference)) > 0:
        z_score = (score - mean(reference)) / sigma
    return percentile, z_score


def score_diff(
    diff: bytes,
    past: list[tuple[history.Commit, bytes]],
    ignore: tuple[str, ...] = DEFAULT_IGNORE,
) -> Result:
    """Score a diff against past commits, oldest first, leaving ignored files out of both."""
    diff = filter_diff(diff, ignore)
    detector = PRDriftDetector()
    for commit, old in past:
        old = filter_diff(old, ignore)
        if commit.is_branch_merge:
            detector.learn(old)
        else:
            detector.observe(old)
    detector.refresh()

    score = detector.score(diff)
    reference = detector.scores[min(WARMUP, len(detector.scores) // 2) :]
    percentile, z_score = rank(score, reference) if score > 0 else (None, None)
    return Result(score, percentile, z_score, len(reference), len(diff))


def score_range(
    repo: str,
    base: str,
    head: str,
    limit: int = 500,
    ignore: tuple[str, ...] = DEFAULT_IGNORE,
) -> Result:
    history.require_full_history(repo)
    diff = history.range_diff(repo, base, head)
    return score_diff(diff, list(history.history(repo, base, limit)), ignore)
