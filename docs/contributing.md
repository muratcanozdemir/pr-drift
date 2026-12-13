# Contributing

The project uses [uv](https://docs.astral.sh/uv/) with the hatchling build backend.

```bash
uv sync
uv run ruff check .
uv run pytest
uv build
```

Build this site with:

```bash
uv run --group docs mkdocs serve -f mkdocs.site.yml
```

`mkdocs.yml` is the Backstage TechDocs configuration; `mkdocs.site.yml` inherits from it and adds the API reference.

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/), which decide the next version number.

## Releasing

[release-please](https://github.com/googleapis/release-please) keeps a release pull request
open with the next version and changelog. Merging it creates the tag and GitHub release,
then builds and attests the distributions. Publishing to PyPI waits for approval in the
`pypi` environment. After publishing, the distributions are attached to the release and the
`v0` tag used by the Action moves to it.

CI on the release pull request waits for a maintainer to approve the run, because the
workflow's own token opened it. The release build runs the tests again before anything is
published.

### GitHub Marketplace

The Action is listed from a release, by hand: GitHub offers no API for it. After a release,
edit it on GitHub, tick **Publish this Action to the GitHub Marketplace**, pick the
categories and save. The first time, this asks you to accept the Marketplace Developer
Agreement, and publishing needs two-factor authentication. Suggested categories: *Code
review* and *Code quality*.
