import unittest

from pr_drift.filters import DEFAULT_IGNORE, filter_diff, is_ignored


def section(path: str, quoted: bool = False) -> bytes:
    a, b = (f'"a/{path}"', f'"b/{path}"') if quoted else (f"a/{path}", f"b/{path}")
    return f"diff --git {a} {b}\n--- {a}\n+++ {b}\n+diff --git is only text here\n".encode()


class TestFilterDiff(unittest.TestCase):
    def test_drops_only_ignored_sections(self):
        kept = section("src/app.py") + section("docs/my notes.md")
        diff = section("uv.lock") + kept + section("web/node_modules/x/index.js")

        self.assertEqual(filter_diff(diff), kept)

    def test_reads_quoted_paths(self):
        self.assertEqual(filter_diff(section("vendor/caf\\303\\251.go", quoted=True)), b"")

    def test_no_patterns_keeps_everything(self):
        diff = section("uv.lock")
        self.assertEqual(filter_diff(diff, ()), diff)

    def test_pattern_kinds(self):
        self.assertTrue(is_ignored("a/b/go.sum", DEFAULT_IGNORE))
        self.assertTrue(is_ignored("static/app.min.js", DEFAULT_IGNORE))
        self.assertTrue(is_ignored("gen/api/v1.py", ["gen/*"]))
        self.assertFalse(is_ignored("src/vendor", DEFAULT_IGNORE))  # a file, not a directory
        self.assertFalse(is_ignored("src/vendored/x.py", DEFAULT_IGNORE))


if __name__ == "__main__":
    unittest.main()
