from collections import deque
from compression.zstd import CompressionParameter, ZstdCompressor, ZstdDict
from statistics import mean, stdev


class PRDriftDetector:
    """Score diffs against a rolling window of earlier ones."""

    def __init__(
        self,
        window_bytes=5_000_000,
        rebuild_every=10,
        level=3,
    ):
        self.window_bytes = window_bytes
        self.rebuild_every = rebuild_every
        self.level = level

        self.history = deque()
        self.history_bytes = 0
        self.scores = []

        self._since_rebuild = 0
        self._dict = None

    def refresh(self):
        """Bring the baseline up to date with everything learned so far."""
        corpus = b"".join(self.history)
        if len(corpus) < 8:  # zstd rejects shorter dictionaries
            return
        self._dict = ZstdDict(corpus, is_raw=True)
        self._since_rebuild = 0

    def _update_history(self, diff: bytes):
        self.history.append(diff)
        self.history_bytes += len(diff)
        while self.history_bytes > self.window_bytes:
            removed = self.history.popleft()
            self.history_bytes -= len(removed)

    def _compressed_size(self, diff: bytes, zstd_dict=None) -> int:
        # zstd's defaults only reach back about 1 MB into the history. A prefix with
        # long-distance matching and a large enough window keeps all of it visible.
        low, high = CompressionParameter.window_log.bounds()
        window_log = (self.window_bytes + len(diff)).bit_length()
        compressor = ZstdCompressor(
            options={
                CompressionParameter.compression_level: self.level,
                CompressionParameter.window_log: min(max(window_log, low), high),
                CompressionParameter.enable_long_distance_matching: 1,
            },
            zstd_dict=zstd_dict.as_prefix if zstd_dict else None,
        )
        return len(compressor.compress(diff, ZstdCompressor.FLUSH_FRAME))

    def score(self, diff: bytes) -> float:
        """Compressed size with history divided by compressed size without it.

        Lower means more familiar; about 1.0 means history did not help.
        Returns 0.0 when there is nothing to compare.
        """
        if not self._dict or len(diff) == 0:
            return 0.0
        return self._compressed_size(diff, self._dict) / self._compressed_size(diff)

    def learn(self, diff: bytes):
        """Add a diff to the baseline without scoring it."""
        self._update_history(diff)
        self._since_rebuild += 1
        if self._since_rebuild >= self.rebuild_every:
            self.refresh()

    def restore(self, diffs: list[bytes], scores: list[float]):
        """Reload a saved baseline. Both lists are oldest first."""
        for diff in diffs:
            self._update_history(diff)
        self.scores.extend(s for s in scores if s > 0)
        self.refresh()

    def observe(self, diff: bytes) -> dict:
        """Score a diff, then add it to the baseline.

        Returns `score`, `z_score` and `history_mb`.
        """
        if self._dict is None:
            self.refresh()

        scored = self._dict is not None and len(diff) > 0
        s = self.score(diff)
        # Unscored diffs report 0.0 and must not skew the z-score statistics.
        if scored:
            self.scores.append(s)

        if scored and len(self.scores) > 30:
            mu = mean(self.scores)
            sigma = stdev(self.scores)
            z = (s - mu) / sigma if sigma > 0 else 0.0
        else:
            z = 0.0

        self.learn(diff)

        return {
            "score": s,
            "z_score": z,
            "history_mb": self.history_bytes / 1e6,
        }
