"""Entry point of the GitHub Action. Configured through INPUT_* environment variables."""

import json
import os
import sys
import urllib.error
import urllib.request

from pr_drift import scoring
from pr_drift.filters import DEFAULT_IGNORE
from pr_drift.history import GitError

MARKER = "<!-- pr-drift -->"


def _input(env: dict, name: str, default: str = "") -> str:
    return env.get(f"INPUT_{name}", "").strip() or default


def _flag(env: dict, name: str, default: str) -> bool:
    value = _input(env, name, default).lower()
    if value not in ("true", "false"):
        raise ValueError(f"{name.lower().replace('_', '-')} must be true or false, not {value!r}")
    return value == "true"


def _number(value: float | None, digits: int) -> str:
    return "" if value is None else f"{value:.{digits}f}"


def outputs(result: scoring.Result) -> dict[str, str]:
    return {
        "score": f"{result.score:.3f}",
        "percentile": _number(result.percentile, 0),
        "z-score": _number(result.z_score, 2),
        "reference-size": str(result.reference_size),
    }


def summary(result: scoring.Result) -> str:
    if result.score == 0:
        verdict = "Not scored: there is no history yet, or nothing left after ignoring files."
    elif result.percentile is None:
        verdict = "Not ranked: the history is too short to compare against."
    else:
        verdict = (
            f"Less familiar than {result.percentile:.0f}% of the "
            f"{result.reference_size} past changes it was compared with."
        )
    values = outputs(result)
    return (
        f"### PR drift\n\n{verdict}\n\n"
        "| score | percentile | z-score | past changes |\n|---|---|---|---|\n"
        f"| {values['score']} | {values['percentile'] or 'n/a'} "
        f"| {values['z-score'] or 'n/a'} | {values['reference-size']} |\n\n"
        "This measures how unfamiliar the change looks, not whether it is good or risky.\n"
    )


def _api(url: str, token: str, method: str = "GET", body: dict | None = None):
    req = urllib.request.Request(
        url, data=None if body is None else json.dumps(body).encode(), method=method
    )
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def upsert_comment(env: dict, text: str):
    """Create the pull request comment, or update the one from an earlier run."""
    with open(env["GITHUB_EVENT_PATH"]) as f:
        number = json.load(f).get("pull_request", {}).get("number")
    if number is None:
        print("::warning::pr-drift: not a pull request event, so no comment was posted")
        return

    token = _input(env, "GITHUB_TOKEN")
    api = f"{env.get('GITHUB_API_URL', 'https://api.github.com')}/repos/{env['GITHUB_REPOSITORY']}"
    body = {"body": f"{MARKER}\n{text}"}
    page = 1
    while comments := _api(f"{api}/issues/{number}/comments?per_page=100&page={page}", token):
        for comment in comments:
            # Never edit a comment a person wrote, even if it quotes the marker.
            if comment["user"]["type"] == "Bot" and comment["body"].startswith(MARKER):
                _api(f"{api}/issues/comments/{comment['id']}", token, "PATCH", body)
                return
        page += 1
    _api(f"{api}/issues/{number}/comments", token, "POST", body)


def run(env: dict) -> int:
    base, head = _input(env, "BASE"), _input(env, "HEAD")
    if not base or not head:
        raise ValueError("set the base and head inputs when not running on a pull_request event")
    threshold = _input(env, "FAIL_ABOVE_PERCENTILE")
    limit = float(threshold) if threshold else None
    if limit is not None and not 0 <= limit <= 100:
        raise ValueError("fail-above-percentile must be between 0 and 100")
    history = int(_input(env, "HISTORY", "500"))
    if history < 1:
        raise ValueError("history must be at least 1")
    comment = _flag(env, "COMMENT", "false")
    ignore = DEFAULT_IGNORE if _flag(env, "DEFAULT_IGNORE", "true") else ()
    ignore += tuple(line.strip() for line in _input(env, "IGNORE").splitlines() if line.strip())

    result = scoring.score_range(_input(env, "REPOSITORY_PATH", "."), base, head, history, ignore)
    text = summary(result)
    print(text)

    with open(env["GITHUB_OUTPUT"], "a") as f:
        f.writelines(f"{name}={value}\n" for name, value in outputs(result).items())
    with open(env["GITHUB_STEP_SUMMARY"], "a") as f:
        f.write(text)

    if comment:
        try:
            upsert_comment(env, text)
        except urllib.error.URLError as exc:
            # Pull requests from forks get a read-only token.
            print(f"::warning::pr-drift: could not post the comment: {exc}")

    if limit is not None and result.percentile is not None and result.percentile > limit:
        print(f"::error::pr-drift: percentile {result.percentile:.0f} is above {limit:g}")
        return 1
    return 0


def main() -> int:
    try:
        return run(dict(os.environ))
    except (GitError, ValueError, OSError) as exc:
        print(f"::error::pr-drift: {' '.join(str(exc).split())}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
