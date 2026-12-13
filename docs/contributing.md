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

CI does not run on the release pull request, because it is opened with the workflow's own
token. The release build runs the tests again before anything is published.
