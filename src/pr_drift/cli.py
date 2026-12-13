"""The `pr-drift` command."""

import argparse
import json
import sys

from pr_drift import __version__, history, scoring, server
from pr_drift.detector import PRDriftDetector
from pr_drift.filters import add_arguments as add_ignore_arguments
from pr_drift.filters import filter_diff, patterns
from pr_drift.storage import Storage


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def replay(args):
    history.require_full_history(args.repo)
    if args.pr_list:
        with open(args.pr_list) as f:
            items = json.load(f)
        entries = (
            (item["pr"], commit, history.commit_diff(args.repo, commit.sha))
            for item in items
            for commit in history.commits(args.repo, item["merge_commit"], limit=1)
        )
    else:
        past = history.history(args.repo, args.ref, args.limit)
        entries = ((commit.sha[:10], commit, diff) for commit, diff in past)

    detector = PRDriftDetector()
    store = Storage(args.db) if args.db else None

    ignore = patterns(args)
    for label, commit, diff in entries:
        diff = filter_diff(diff, ignore)
        if commit.is_branch_merge:
            detector.learn(diff)
            continue

        metrics = detector.observe(diff)
        if store:
            store.record(
                owner="local",
                repo="replay",
                pr_number=label if isinstance(label, int) else 0,
                diff_bytes=len(diff),
                score=metrics["score"],
                z_score=metrics["z_score"],
                diff=diff,
            )
        name = f"PR {label:4d}" if isinstance(label, int) else label
        print(f"{name} score={metrics['score']:.3f} z={metrics['z_score']:.2f}  {commit.subject}")


def score(args):
    result = scoring.score_range(
        args.repo, args.base, args.head, args.history, patterns(args)
    )
    if args.json:
        print(json.dumps(result.as_dict()))
        return
    percentile = "n/a" if result.percentile is None else f"{result.percentile:.0f}"
    z_score = "n/a" if result.z_score is None else f"{result.z_score:.2f}"
    print(
        f"score={result.score:.3f} percentile={percentile} z={z_score} "
        f"reference={result.reference_size}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pr-drift", description="Measure how unusual a change is for a repository."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(required=True, metavar="command")

    p = commands.add_parser("score", help="score the changes between two refs")
    p.add_argument("--repo", default=".", help="path to the git repository (default: .)")
    p.add_argument("--base", required=True, help="branch or commit the change goes into")
    p.add_argument("--head", default="HEAD", help="branch or commit to score (default: HEAD)")
    p.add_argument(
        "--history", type=positive_int, default=500, help="past commits to learn from (default: 500)"
    )
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    add_ignore_arguments(p)
    p.set_defaults(run=score)

    p = commands.add_parser("replay", help="score the past commits of a repository")
    p.add_argument("--repo", default=".", help="path to the git repository (default: .)")
    p.add_argument("--ref", default="HEAD", help="history to replay (default: HEAD)")
    p.add_argument("--limit", type=positive_int, help="replay only the newest N commits")
    p.add_argument("--pr-list", help="JSON list of {pr, merge_commit} to replay instead")
    p.add_argument("--db", help="also store results in this SQLite database")
    add_ignore_arguments(p)
    p.set_defaults(run=replay)

    p = commands.add_parser("serve", help="run the GitHub webhook server")
    server.add_arguments(p)
    p.set_defaults(run=server.run)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except (history.GitError, OSError) as exc:
        print(f"pr-drift: {exc}", file=sys.stderr)
        return 1
    return 0
