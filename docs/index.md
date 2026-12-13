# PR Drift

**Unsupervised pull request drift detection using compression.**

PR Drift measures how much a new change deviates from what a repository has seen before, using zstd compression. No embeddings, no training, no labels, no ML stack. Only git diffs, compression and statistics.

- [Installation](installation.md)
- [Command line](usage.md)
- [GitHub Action](github-action.md)
- [Webhook server](webhook.md)
- [How it works](how-it-works.md)
- [Evaluation](evaluation.md)
