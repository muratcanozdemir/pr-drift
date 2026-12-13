"""Read pull-request-sized diffs out of a local git repository."""

import re
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass


class GitError(RuntimeError):
    pass


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str

    @property
    def is_branch_merge(self) -> bool:
        """True for merges of one branch into another, as opposed to pull requests."""
        return re.match(r"Merge (remote-tracking )?branch ", self.subject) is not None


def _git(repo: str, *args: str) -> bytes:
    try:
        return subprocess.run(
            ["git", "-C", repo, *args], check=True, capture_output=True
        ).stdout
    except subprocess.CalledProcessError as exc:
        raise GitError(exc.stderr.decode(errors="replace").strip()) from exc


def resolve(repo: str, ref: str) -> str:
    """Turn a ref into a commit SHA, so that it cannot be read as a git option."""
    out = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
    return out.decode().strip()


def require_full_history(repo: str):
    if _git(repo, "rev-parse", "--is-shallow-repository").strip() == b"true":
        raise GitError(
            "shallow clone: the baseline needs the history "
            "(with actions/checkout, set fetch-depth: 0)"
        )


def commits(repo: str, ref: str = "HEAD", limit: int | None = None) -> list[Commit]:
    """First-parent commits that have a parent, oldest first, the newest `limit` of them."""
    args = ["log", "--first-parent", "--min-parents=1", "--format=%H%x09%s"]
    if limit is not None:
        args.append(f"--max-count={limit}")
    out = _git(repo, *args, resolve(repo, ref)).decode(errors="replace")
    found = [Commit(*line.split("\t", 1)) for line in out.split("\n") if line]
    return found[::-1]


def _diff(repo: str, *revs: str) -> bytes:
    # Ignore local diff drivers and colours so that scores do not depend on the machine.
    return _git(repo, "diff", "--no-color", "--no-ext-diff", "--no-textconv", *revs, "--")


def commit_diff(repo: str, commit: str) -> bytes:
    """Diff between a commit and its first parent."""
    # "git show" prints nothing for a cleanly merged commit, so diff explicitly.
    sha = resolve(repo, commit)
    return _diff(repo, f"{sha}^1", sha)


def range_diff(repo: str, base: str, head: str) -> bytes:
    """What a pull request from head into base would change."""
    return _diff(repo, f"{resolve(repo, base)}...{resolve(repo, head)}")


def history(repo: str, ref: str = "HEAD", limit: int | None = None) -> Iterator[tuple[Commit, bytes]]:
    for commit in commits(repo, ref, limit):
        yield commit, commit_diff(repo, commit.sha)
