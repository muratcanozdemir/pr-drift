import contextlib
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from gitrepo import commit, git, module, with_history

from pr_drift import action


class TestRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        repo = with_history(self.tmp / "r", 30)
        git(repo, "switch", "-q", "-c", "feature")
        noise = "".join(chr(33 + (i * 7919 + i * i) % 90) for i in range(3000))
        commit(repo, "odd change", {"blob.txt": noise, "src/extra.py": module(99)})
        event = self.tmp / "event.json"
        event.write_text(json.dumps({"pull_request": {"number": 4}}))
        self.env = {
            "INPUT_BASE": "main",
            "INPUT_HEAD": "feature",
            "INPUT_REPOSITORY_PATH": str(repo),
            "INPUT_GITHUB_TOKEN": "t",
            "GITHUB_OUTPUT": str(self.tmp / "output"),
            "GITHUB_STEP_SUMMARY": str(self.tmp / "summary"),
            "GITHUB_EVENT_PATH": str(event),
            "GITHUB_REPOSITORY": "a/b",
        }

    def run_action(self, **inputs):
        env = self.env | {f"INPUT_{k.upper()}": v for k, v in inputs.items()}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = action.run(env)
        return code, out.getvalue()

    def read_outputs(self):
        lines = (self.tmp / "output").read_text().splitlines()
        return dict(line.split("=", 1) for line in lines)

    def test_writes_outputs_and_summary(self):
        code, _ = self.run_action()

        self.assertEqual(code, 0)
        values = self.read_outputs()
        self.assertGreater(float(values["score"]), 0)
        self.assertEqual(values["percentile"], "100")
        self.assertIn("### PR drift", (self.tmp / "summary").read_text())

    def test_fails_above_the_threshold(self):
        code, out = self.run_action(fail_above_percentile="90")

        self.assertEqual(code, 1)
        self.assertIn("::error::", out)

    def test_ignore_lines_are_applied(self):
        self.run_action(ignore="blob.txt\n\nsrc/*\n")

        self.assertEqual(self.read_outputs()["score"], "0.000")

    def test_rejects_bad_inputs(self):
        for inputs in (
            {"base": ""},
            {"fail_above_percentile": "101"},
            {"history": "0"},
            {"comment": "yes"},
        ):
            with self.assertRaises(ValueError, msg=inputs):
                self.run_action(**inputs)

    @patch("pr_drift.action._api")
    def test_creates_a_comment(self, api):
        quoted = {"id": 1, "user": {"type": "User"}, "body": action.MARKER}
        api.side_effect = [[quoted], [], {}]

        self.run_action(comment="true")

        url, _, method, body = api.call_args.args
        self.assertEqual(method, "POST")
        self.assertTrue(url.endswith("/repos/a/b/issues/4/comments"))
        self.assertTrue(body["body"].startswith(action.MARKER))

    @patch("pr_drift.action._api")
    def test_updates_its_earlier_comment(self, api):
        earlier = {"id": 9, "user": {"type": "Bot"}, "body": action.MARKER + "\nold"}
        api.side_effect = [[earlier], {}]

        self.run_action(comment="true")

        url, _, method, _ = api.call_args.args
        self.assertEqual((method, url.rsplit("/", 2)[1:]), ("PATCH", ["comments", "9"]))

    @patch("pr_drift.action._api", side_effect=urllib.error.URLError("read-only token"))
    def test_a_refused_comment_only_warns(self, _):
        code, out = self.run_action(comment="true")

        self.assertEqual(code, 0)
        self.assertIn("::warning::", out)


if __name__ == "__main__":
    unittest.main()
