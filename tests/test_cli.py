import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from gitrepo import commit, git, module, with_history

from pr_drift import cli, scoring


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TestCli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = with_history(self.tmp / "r", 70)
        git(self.repo, "switch", "-q", "-c", "feature")

    def score(self, files):
        commit(self.repo, "change", files)
        code, out, err = run("score", "--repo", str(self.repo), "--base", "main", "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_familiar_change_scores_lower_than_an_alien_one(self):
        familiar = self.score({"src/module_99.py": module(99)})
        git(self.repo, "switch", "-q", "-C", "feature", "main")
        noise = "".join(chr(33 + (i * 7919 + i * i) % 90) for i in range(3000))
        alien = self.score({"blob.txt": noise})

        self.assertLess(familiar["score"], alien["score"])
        self.assertLess(familiar["percentile"], alien["percentile"])
        self.assertIsNotNone(alien["z_score"])
        self.assertGreaterEqual(alien["reference_size"], scoring.MIN_FOR_Z)

    def test_ignored_files_are_left_out(self):
        self.assertEqual(self.score({"uv.lock": module(1)})["score"], 0.0)

        _, out, _ = run(
            "score", "--repo", str(self.repo), "--base", "main", "--json", "--no-default-ignore"
        )

        self.assertGreater(json.loads(out)["score"], 0.0)

    def test_no_changes_is_not_ranked(self):
        code, out, _ = run("score", "--repo", str(self.repo), "--base", "main")

        self.assertEqual(code, 0)
        self.assertIn("score=0.000 percentile=n/a z=n/a", out)

    def test_replay_stores_results_only_when_asked(self):
        db = self.tmp / "out.db"

        code, out, _ = run("replay", "--repo", str(self.repo), "--limit", "3", "--db", str(db))

        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 3)
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM pr_events").fetchone()[0], 3)

    def test_replay_of_a_pr_list(self):
        sha = git(self.repo, "rev-parse", "main")
        prs = self.tmp / "prs.json"
        prs.write_text(json.dumps([{"pr": 7, "merge_commit": sha}]))

        code, out, _ = run("replay", "--repo", str(self.repo), "--pr-list", str(prs))

        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("PR    7 score=0.000"), out)

    def test_reports_git_errors_without_a_traceback(self):
        code, _, err = run("score", "--repo", str(self.repo), "--base", "nope")

        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("pr-drift: "), err)

    def test_history_must_be_positive(self):
        with self.assertRaises(SystemExit):
            run("score", "--base", "main", "--history", "0")


class TestRank(unittest.TestCase):
    def test_needs_enough_reference_scores(self):
        self.assertEqual(scoring.rank(0.5, [0.4] * 9), (None, None))
        percentile, z_score = scoring.rank(0.5, [0.4] * 5 + [0.6] * 5)
        self.assertEqual(percentile, 50)
        self.assertIsNone(z_score)


if __name__ == "__main__":
    unittest.main()
