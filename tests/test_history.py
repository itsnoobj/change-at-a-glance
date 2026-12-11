"""Tests for history.py: commits grouped into changes, and the history page."""
import re, unittest
from unittest import mock

from _util import chdir, load_cli, new_repo, quiet
import change
import history
import to_history
from to_mermaid import comp_id

cli = load_cli()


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


def story_repo(case):
    """A repo with 3 changes: S1.1 (2 commits), Plan (no ID), S1.2 (edge api -> core)."""
    r = new_repo(case)
    r.commit("init", {"core/db.py": "X = 1\n", "tickets.md": "- S1.1\n- S1.2\n"})
    r.commit("S1.1 add api", {"api/app.py": "Y = 1\n"})
    r.commit("S1.1 fix api", {"api/app.py": "Y = 2\n"})
    r.commit("Plan E2: `a|b` [x] #1", {"docs/plan.md": "p\n"})
    r.commit("S1.2 api uses core", {"api/app.py": "import core.db\nY = 2\n"})
    return r


class TestSlug(unittest.TestCase):
    def test_github_rules(self):
        seen = {}
        self.assertEqual(to_history.slug("S1.1 files with +N −M", seen), "s11-files-with-n-m")
        self.assertEqual(to_history.slug("Plan E2: `a|b` [x] #1", seen), "plan-e2-ab-x-1")
        self.assertEqual(to_history.slug("S1.1 files with +N −M", seen), "s11-files-with-n-m-1")
        self.assertEqual(to_history.slug("s11-files-with-n-m-1", seen), "s11-files-with-n-m-1-1")
        self.assertEqual(to_history.slug("Café_x", seen), "café_x")


class TestRender(unittest.TestCase):
    def test_page(self):
        r = story_repo(self)
        sha = lambda rev: r.git("rev-parse", rev).strip()[:7]
        first, page = to_history.render("HEAD~4...HEAD", cwd=r.path)
        self.assertEqual(first, "vchange history HEAD~4...HEAD: 3 changes · 2 files · +3 −0")
        self.assertTrue(page.startswith("# vchange history HEAD\\~4...HEAD\n\n" + first + "\n\nLegend: "))
        heads = re.findall(r"^## (.*)$", page, re.M)
        self.assertEqual(heads, ["S1.1 add api", "Plan E2: \\`a\\|b\\` \\[x\\] \\#1", "S1.2 api uses core"])
        self.assertIn("| 1 | [S1.1 add api](#s11-add-api) | 1 | +1 −0 | +0 −0 |", page)
        self.assertIn("(#plan-e2-ab-x-1) | 1 | +1 −0 | +0 −0 |", page)
        self.assertIn("| 3 | [S1.2 api uses core](#s12-api-uses-core) | 1 | +1 −0 | +1 −0 |", page)
        self.assertIn(f"compared to: base ({sha('HEAD~4')}) → {sha('HEAD~2')} · 2 commits\n", page)
        self.assertIn("compared to: Plan E2: \\`a\\|b\\` \\[x\\] \\#1"
                      f" ({sha('HEAD~1')}) → {sha('HEAD')} · 1 commit\n", page)
        self.assertIn(f"\nvchange {sha('HEAD~4')}...{sha('HEAD~2')}: 1 files +1 −0 · components 0 changed,"
                      " 1 added, 0 removed", page)
        last = page.split("## S1.2")[1]
        self.assertIn(f'  {comp_id("api")} -->|"1"| {comp_id("core")}\n  linkStyle 0 ', last)
        self.assertIn("Tickets: S1.2\n", last)
        self.assertIn("| api | `api/app.py` | +1 −0 |", last)
        self.assertEqual(page.count("```mermaid\n"), 2)  # S7.1: no diagram without an import edge
        self.assertEqual(page.count("### Components\n"), 3)
        self.assertRegex(last, r"(?s)Tickets: S1\.2\n\n### Components\n\nArrow A → B[^\n]*\n\n```mermaid\n.*```\n\n"
                         r"### File flow\n\nArrow A → B: A imports B[^\n]*\n\n```mermaid\n.*\|\"core\.db\"\|.*```\n\n### Files\n\n\| component ")
        self.assertIn("Not in diagram (no imports to or from other components): docs +1 \u22120\n", page)
        self.assertEqual(to_history.render("HEAD~4...HEAD", cwd=r.path)[1], page)  # deterministic
        self.assertEqual(len(to_history.render("HEAD~4...HEAD", "commit", r.path)[1].split("\n## ")), 5)

    def test_empty(self):
        r = story_repo(self)
        first, page = to_history.render("HEAD...HEAD", cwd=r.path)
        self.assertEqual(first, "vchange history HEAD...HEAD: 0 changes · 0 files · +0 −0")
        self.assertTrue(page.endswith("No commits in this range.\n"))

    def test_one_graph_parse_per_commit(self):
        r = story_repo(self)
        with mock.patch.object(change.graph, "build", wraps=change.graph.build) as build, \
                mock.patch.object(change.graph, "parse_file", wraps=change.graph.parse_file) as raw:
            to_history.render("HEAD~4...HEAD", cwd=r.path)
        self.assertEqual(build.call_count, 4)  # base + the last commit of each of the 3 changes
        self.assertEqual(raw.call_count, 3)  # core/db.py, api/app.py twice (2 blob shas)


class TestCli(unittest.TestCase):
    def test_history(self):
        r = story_repo(self)
        with chdir(r.path / "api"), mock.patch.object(cli, "Popen") as popen:
            code, out, err = quiet(cli.main, ["history", "HEAD~4...HEAD"])
        self.assertEqual(code, 0, err)
        popen.assert_not_called()
        first, path = out.splitlines()
        self.assertTrue(first.startswith("vchange history HEAD~4...HEAD: 3 changes"))
        self.assertEqual(path, str(r.path / ".vchange" / "history.md"))
        with open(path, "rb") as f:
            page = f.read()
        self.assertIn(f'{comp_id("api")} -->|"1"| {comp_id("core")}'.encode(), page)  # also from a subfolder
        self.assertEqual(r.git("status", "--porcelain"), "")
        with chdir(r.path), mock.patch.object(cli, "Popen") as popen, \
                mock.patch.object(cli.shutil, "which", return_value="/bin/mo"):
            code, out, _ = quiet(cli.main, ["history", "HEAD~4...HEAD", "--by", "commit", "--mo"])
        self.assertEqual(code, 0)
        self.assertEqual([c[0][0] for c in popen.call_args_list], [["/bin/mo", path]])
        self.assertIn("4 changes", out)
        with chdir(r.path), mock.patch.object(cli.shutil, "which", return_value=None):
            code, _, err = quiet(cli.main, ["history", "HEAD~1...HEAD", "--mo"])
        self.assertEqual((code, err), (0, "vchange: mo is not on PATH; history.md not opened\n"))

    def test_errors(self):
        r = story_repo(self)
        with chdir(r.path):
            self.assertEqual(quiet(cli.main, ["history", "a..b", "c..d"])[0], 2)
            self.assertEqual(quiet(cli.main, ["history", "HEAD~1..HEAD", "--by", "file"])[0], 2)
            self.assertEqual(quiet(cli.main, ["history", "HEAD~1..HEAD", "--by"])[0], 2)
            self.assertEqual(quiet(cli.main, ["history", "nope...HEAD"])[0], 1)
            code, out, _ = quiet(cli.main, ["history"])  # default range main...HEAD: no commits
        self.assertEqual(code, 0)
        self.assertIn("main...HEAD: 0 changes", out)


if __name__ == "__main__":
    unittest.main()
