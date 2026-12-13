"""Measure how unusual a change is for a repository, using zstd compression."""

from importlib.metadata import PackageNotFoundError, version

from pr_drift.detector import PRDriftDetector

try:
    __version__ = version("pr-drift")
except PackageNotFoundError:  # running from a source tree
    __version__ = "0.0.0"

__all__ = ["PRDriftDetector", "__version__"]
