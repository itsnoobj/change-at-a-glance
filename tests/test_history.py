"""Tests for history.py: commits grouped into changes, and the history page."""
import unittest

from _util import new_repo
import change
import history


def C(*subjects):
    return [(f"{i:040x}", s) for i, s in enumerate(subjects, 1)]


class TestLeadId(unittest.TestCase):
    def test_lead_id(self):
        self.assertEqual(change.lead_id("S1.2 edges"), "S1.2")
        self.assertEqual(change.lead_id("  T1.2.3: x"), "T1.2.3")
        self.assertIsNone(change.lead_id("S3 is a word"))  # no tickets.md: dotted IDs only
        self.assertEqual(change.lead_id("S3 x", known={"S3"}), "S3")
        self.assertIsNone(change.lead_id("S9.9 x", known={"S1.1"}))  # not in tickets.md
        self.assertIsNone(change.lead_id("fix S1.2"))  # not at the start
        self.assertIsNone(change.lead_id("S1.2x y"))

    def test_lead_title(self):
        self.assertEqual(change.lead_title("S1.2  edges  from imports", "S1.2"), "S1.2 edges from imports")
        self.assertEqual(change.lead_title("S1.2: x", "S1.2"), "S1.2 x")
        self.assertEqual(change.lead_title("S1.2", "S1.2"), "S1.2")
        self.assertEqual(change.lead_title(" Plan  E5 ", None), "Plan E5")


class TestGroup(unittest.TestCase):
    def test_by_ticket(self):
        cs = history.group(C("S1.1 a", "S1.1 fix b", "Plan E2", "S1.2 c", "S1.1 d", "S1.1 e"), start="b" * 40)
        self.assertEqual([c["title"] for c in cs], ["S1.1 a", "Plan E2", "S1.2 c", "S1.1 d"])
        self.assertEqual([len(c["commits"]) for c in cs], [2, 1, 1, 2])
        self.assertEqual([c["id"] for c in cs], ["S1.1", None, "S1.2", "S1.1"])
        self.assertEqual(cs[0]["from"], "b" * 40)
        self.assertEqual(cs[0]["to"], f"{2:040x}")
        self.assertEqual([c["from"] for c in cs[1:]], [c["to"] for c in cs[:-1]])

    def test_no_id_commits_never_merge(self):
        self.assertEqual(len(history.group(C("wip", "wip"))), 2)

    def test_by_commit(self):
        cs = history.group(C("S1.1 a", "S1.1 b", "x"), by="commit")
        self.assertEqual([c["title"] for c in cs], ["S1.1 a", "S1.1 b", "x"])

    def test_bad_by(self):
        with self.assertRaises(ValueError):
            history.group([], by="file")


class TestChanges(unittest.TestCase):
    def test_repo(self):
        r = new_repo(self)
        r.commit("init", {"a/x.py": "X = 1\n", "tickets.md": "- S1 · S1.1 · S2\n"})
        base = r.git("rev-parse", "HEAD").strip()
        r.commit("S1 one", {"a/x.py": "X = 2\n"})
        r.commit("S1 two", {"a/x.py": "X = 3\n"})
        r.git("checkout", "-q", "-b", "side")
        r.commit("S2 side work", {"b/y.py": "Y = 1\n"})
        r.git("checkout", "-q", "main")
        r.git("merge", "-q", "--no-ff", "-m", "Merge side", "side")
        r.commit("S3 not in tickets.md", {"a/x.py": "X = 4\n"})
        b, cs = history.changes(f"{base}...HEAD", cwd=r.path)
        self.assertEqual(b, base)
        self.assertEqual([c["title"] for c in cs], ["S1 one", "Merge side", "S3 not in tickets.md"])
        self.assertEqual([len(c["commits"]) for c in cs], [2, 1, 1])  # first parent only
        self.assertEqual(cs[0]["from"], base)
        self.assertEqual(cs[-1]["to"], r.git("rev-parse", "HEAD").strip())
        self.assertEqual(len(history.changes(f"{base}..HEAD", by="commit", cwd=r.path)[1]), 4)


if __name__ == "__main__":
    unittest.main()
