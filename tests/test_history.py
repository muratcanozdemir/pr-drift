import tempfile
import unittest
from pathlib import Path

from gitrepo import commit, git, init, with_history

from pr_drift import history


class TestHistory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_lists_commits_with_a_parent_oldest_first(self):
        repo = with_history(self.tmp / "r", 4)

        found = history.commits(str(repo))

        self.assertEqual([c.subject for c in found], ["add module 1", "add module 2",
                                                      "add module 3"])  # fmt: skip
        newest = history.commits(str(repo), limit=2)
        self.assertEqual([c.subject for c in newest], ["add module 2", "add module 3"])

    def test_diff_of_a_merge_is_against_its_first_parent(self):
        repo = with_history(self.tmp / "r", 2)
        git(repo, "switch", "-q", "-c", "feature")
        commit(repo, "feature work", {"feature.txt": "from the feature\n"})
        git(repo, "switch", "-q", "main")
        git(repo, "merge", "-q", "--no-ff", "-m", "Merge pull request #1 from a/b", "feature")

        diff = history.commit_diff(str(repo), "HEAD")

        self.assertIn(b"+from the feature", diff)

    def test_range_diff_ignores_later_work_on_the_base(self):
        repo = with_history(self.tmp / "r", 2)
        git(repo, "switch", "-q", "-c", "feature")
        commit(repo, "feature work", {"feature.txt": "from the feature\n"})
        git(repo, "switch", "-q", "main")
        commit(repo, "later", {"later.txt": "from main\n"})

        diff = history.range_diff(str(repo), "main", "feature")

        self.assertIn(b"+from the feature", diff)
        self.assertNotIn(b"from main", diff)

    def test_branch_merges_are_recognised(self):
        cases = {
            "Merge branch 'stable'": True,
            "Merge remote-tracking branch 'origin/main'": True,
            "Merge pull request #1 from a/b": False,
            "add a feature": False,
        }
        for subject, expected in cases.items():
            self.assertEqual(history.Commit("x", subject).is_branch_merge, expected, subject)

    def test_refs_cannot_be_read_as_options(self):
        repo = with_history(self.tmp / "r", 2)
        with self.assertRaises(history.GitError):
            history.range_diff(str(repo), "--output=/tmp/x", "HEAD")

    def test_shallow_clones_are_rejected(self):
        repo = with_history(self.tmp / "r", 3)
        git(self.tmp, "clone", "-q", "--depth=1", repo.as_uri(), "shallow")

        with self.assertRaisesRegex(history.GitError, "fetch-depth"):
            history.require_full_history(str(self.tmp / "shallow"))

    def test_not_a_repository(self):
        init(self.tmp / "r")
        with self.assertRaises(history.GitError):
            history.commits(str(self.tmp / "r"))


if __name__ == "__main__":
    unittest.main()
