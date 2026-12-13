"""Measure how unusual a change is for a repository, using zstd compression."""

from pr_drift.detector import PRDriftDetector

__version__ = "0.1.0"  # x-release-please-version

__all__ = ["PRDriftDetector", "__version__"]
