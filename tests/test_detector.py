import random
import unittest

from pr_drift.detector import PRDriftDetector


class TestPRDriftDetector(unittest.TestCase):

    def setUp(self):
        self.detector = PRDriftDetector(
            window_bytes=100_000,
            rebuild_every=5,
        )

    def test_cold_start(self):
        diff = b"diff --git a/foo.py b/foo.py\n+print('hi')"
        metrics = self.detector.observe(diff)
        self.assertEqual(metrics["score"], 0.0)
        self.assertEqual(metrics["z_score"], 0.0)

    def test_unscored_diffs_stay_out_of_statistics(self):
        diff = b"diff --git a/foo.py b/foo.py\n+print('hi')"

        self.detector.observe(diff)  # no history yet
        self.detector.observe(b"")
        self.assertEqual(self.detector.scores, [])

        self.detector.observe(diff)
        self.assertEqual(len(self.detector.scores), 1)

    def test_whole_window_stays_visible(self):
        detector = PRDriftDetector(window_bytes=5_000_000, rebuild_every=1)
        old = random.Random(1).randbytes(20_000)
        detector.learn(old)
        detector.learn(random.Random(2).randbytes(4_000_000))

        self.assertLess(detector.score(old), 0.1)

    def test_restore_matches_live_detector(self):
        diffs = [b"diff --git a/f%d b/f%d\n+value = %d" % (i, i, i) for i in range(11)]  # the live one has just rebuilt after 11
        for diff in diffs:
            self.detector.observe(diff)

        restored = PRDriftDetector(window_bytes=100_000, rebuild_every=5)
        restored.restore(diffs, self.detector.scores)

        self.assertEqual(restored.observe(diffs[3]), self.detector.observe(diffs[3]))

    def test_tiny_first_diff(self):
        self.detector.observe(b"+x")
        self.assertEqual(self.detector.observe(b"+x")["score"], 0.0)

    def test_repeated_diff(self):
        diff = b"diff --git a/foo.py b/foo.py\n+print('hi')"

        scores = []
        for _ in range(20):
            metrics = self.detector.observe(diff)
            scores.append(metrics["score"])

        # Periodic dictionary rebuild (every 5 observations) causes a small,
        # bounded step in the score even for an identical repeated diff.
        self.assertLess(max(scores[10:]) - min(scores[10:]), 0.05)

    def test_novel_diff(self):
        base = b"diff --git a/foo.py b/foo.py\n+print('hi')"
        # Genuinely novel content: unique, non-repeating bytes that can't
        # compress well against themselves or the trained dictionary.
        novel = random.Random(42).randbytes(2000)

        for _ in range(20):
            self.detector.observe(base)

        metrics = self.detector.observe(novel)
        self.assertGreater(metrics["score"], 0.5)

    def test_size_bias(self):
        small = b"a\n" * 500
        large = b"a\n" * 5_000

        for _ in range(20):
            self.detector.observe(small)

        s1 = self.detector.observe(small)["score"]
        s2 = self.detector.observe(large)["score"]

        # Compression ratio should be roughly similar for the same repeated
        # structure, once inputs are large enough that zstd frame overhead
        # doesn't dominate (very small inputs, e.g. <200 bytes, are noisy).
        self.assertAlmostEqual(s1, s2, delta=0.05)

    def test_rebuild_stability(self):
        diff = b"diff --git a/foo.py b/foo.py\n+print('hi')"

        for _ in range(50):
            self.detector.observe(diff)

        metrics1 = self.detector.observe(diff)
        metrics2 = self.detector.observe(diff)

        # Rebuild should not cause wild jumps
        self.assertAlmostEqual(
            metrics1["score"],
            metrics2["score"],
            delta=0.05
        )


if __name__ == "__main__":
    unittest.main()
