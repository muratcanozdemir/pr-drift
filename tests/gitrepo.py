"""A small real git repository for tests."""

import subprocess
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip


def init(path: Path) -> Path:
    path.mkdir(exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    return path


def commit(repo: Path, message: str, files: dict[str, str]) -> str:
    for name, content in files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def module(i: int) -> str:
    return "".join(
        f"def handler_{i}_{j}(request):\n    return response(request.value_{j})\n\n"
        for j in range(8)
    )


def with_history(path: Path, count: int) -> Path:
    repo = init(path)
    for i in range(count):
        commit(repo, f"add module {i}", {f"src/module_{i}.py": module(i)})
    return repo
