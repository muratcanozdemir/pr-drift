"""Leave machine-written files out of a diff before scoring it."""

import argparse
import re
from collections.abc import Iterable
from fnmatch import fnmatchcase

# A pattern without a slash matches a file name. A pattern ending in a slash matches
# a directory of that name anywhere. Other patterns match the whole path.
DEFAULT_IGNORE = (
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "uv.lock",
    "poetry.lock",
    "Pipfile.lock",
    "Cargo.lock",
    "Gemfile.lock",
    "composer.lock",
    "go.sum",
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.snap",
    "*_pb2.py",
    "*.pb.go",
    "node_modules/",
    "vendor/",
)

_SECTION = re.compile(rb"^(?=diff --git )", re.MULTILINE)


def _path(section: bytes) -> str:
    header = section.split(b"\n", 1)[0].decode(errors="replace")
    # 'diff --git a/old b/new', with both halves quoted if the name is unusual.
    return header.rstrip('"').rsplit(" b/", 1)[-1].rsplit(' "b/', 1)[-1]


def is_ignored(path: str, patterns: Iterable[str]) -> bool:
    parts = path.split("/")
    for pattern in patterns:
        if pattern.endswith("/"):
            if pattern[:-1] in parts[:-1]:
                return True
        elif fnmatchcase(path if "/" in pattern else parts[-1], pattern):
            return True
    return False


def filter_diff(diff: bytes, patterns: Iterable[str] = DEFAULT_IGNORE) -> bytes:
    """Drop the per-file sections of a git diff whose path matches a pattern."""
    patterns = tuple(patterns)
    if not patterns:
        return diff
    return b"".join(
        section
        for section in _SECTION.split(diff)
        if not section.startswith(b"diff --git ") or not is_ignored(_path(section), patterns)
    )


def add_arguments(parser: argparse.ArgumentParser):
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="PATTERN",
        help="also leave out files matching this pattern (repeatable)",
    )
    parser.add_argument(
        "--no-default-ignore",
        action="store_true",
        help="score lockfiles and generated files too",
    )


def patterns(args: argparse.Namespace) -> tuple[str, ...]:
    defaults = () if args.no_default_ignore else DEFAULT_IGNORE
    return (*defaults, *args.ignore)
