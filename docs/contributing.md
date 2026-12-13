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
