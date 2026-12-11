"""Tests for hosts.py and `vchange pr` / `vchange mr` with fake gh and glab on PATH."""
import json, os, stat, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

from _util import chdir, load_cli, new_repo, quiet
import hosts
from to_mermaid import comp_id as C

cli = load_cli()

# A fake gh / glab: state is one JSON file in $FAKE_STATE; every call is logged.
FAKE = r'''#!PYTHON
import json, os, sys
state = os.environ["FAKE_STATE"]
d = json.load(open(state))
d.setdefault("calls", []).append(sys.argv[1:])
a = sys.argv[1:]
tool = os.path.basename(sys.argv[0])
if d.get("fail"):
    sys.stderr.write("HTTP 404: not found\n"); json.dump(d, open(state, "w")); sys.exit(1)
if a[:2] in (["pr", "view"], ["mr", "view"]):
    if tool == "gh":
        print(json.dumps({"body": d["body"], "baseRefName": d["base"], "headRefName": d["head"],
                          "baseRefOid": d["base_sha"], "headRefOid": d["head_sha"]}))
    else:
        print(json.dumps({"description": d["body"], "target_branch": d["base"], "source_branch": d["head"],
                          "diff_refs": {"base_sha": d["base_sha"], "head_sha": d["head_sha"],
                                        "start_sha": d["base_sha"]}}))
elif a[:2] in (["pr", "edit"], ["mr", "update"]):
    assert a[3] == ("--body-file" if tool == "gh" else "--description-file") and a[4] == "-", a
    d["body"] = sys.stdin.read()
    d["edits"] = d.get("edits", 0) + 1
json.dump(d, open(state, "w"))
'''


class Splice(unittest.TestCase):
    def test_append_replace_idempotent(self):
        b1 = hosts.splice("Intro text.\n", "diagram 1\n")
        self.assertEqual(b1, f"Intro text.\n\n{hosts.START}\ndiagram 1\n{hosts.END}\n")
        self.assertEqual(hosts.splice(b1, "diagram 1\n"), b1)
        b2 = hosts.splice(b1 + "\nOutro.\n", "diagram 2")
        self.assertEqual(b2, f"Intro text.\n\n{hosts.START}\ndiagram 2\n{hosts.END}\n\nOutro.\n")
        self.assertEqual(hosts.splice("", "d"), f"{hosts.START}\nd\n{hosts.END}\n")
        self.assertEqual(hosts.splice(None, "d"), f"{hosts.START}\nd\n{hosts.END}\n")

    def test_duplicate_blocks_collapse(self):
        blk = hosts.block("old")
        got = hosts.splice(f"a\n{blk}\nb\n{blk}\nc", "new")
        self.assertEqual(got.count(hosts.START), 1)
        self.assertEqual("a\n" + hosts.block("new") + "\nb\nc", got)

    def test_orphan_start_keeps_user_text(self):  # review #1
        S = hosts.START
        b = "Intro\n" + S + "\nold\n\n## Testing\nI ran the e2e suite.\n"
        b2 = hosts.splice(hosts.splice(b, "N1"), "N2")
        self.assertIn("## Testing\nI ran the e2e suite.\n", b2)
        self.assertTrue(b2.startswith(b))
        self.assertTrue(b2.endswith(hosts.block("N2") + "\n"))
        self.assertEqual(hosts.splice(b2, "N2"), b2)

    def test_markers_in_code_fence_or_inline_ignored(self):  # review #6
        S, E = hosts.START, hosts.END
        for body in ("How to use:\n```\n" + S + "\n(here)\n" + E + "\n```\n",
                     "How to use:\n~~~~md\n" + S + "\n(here)\n" + E + "\n~~~~\n",
                     "Inline " + S + " x " + E + " text\n"):
            got = hosts.splice(body, "NEW")
            self.assertTrue(got.startswith(body), body)
            self.assertTrue(got.endswith(hosts.block("NEW") + "\n"))

    def test_crlf_kept(self):
        body = "a\r\n" + hosts.START + "\r\nold\r\n" + hosts.END + "\r\nb\r\n"
        self.assertEqual(hosts.splice(body, "new"), "a\r\n" + hosts.block("new") + "\r\nb\r\n")

    def test_run_errors(self):
        with self.assertRaises(hosts.HostError):
            hosts.run(["/nonexistent/tool"])
        with self.assertRaises(hosts.HostError):
            hosts.run([sys.executable, "-c", "import sys; sys.exit(3)"])
        with self.assertRaises(hosts.HostError):
            hosts._json("not json", "gh")
        with self.assertRaisesRegex(hosts.HostError, "glab returned no diff_refs.head_sha"):
            hosts._need({"diff_refs": None}, ["diff_refs", "head_sha"], "glab")


class Fake(unittest.TestCase):
    TOOL = "gh"
    CMD = "pr"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        bindir = Path(d.name)
        tool = bindir / self.TOOL
        tool.write_text(FAKE.replace("PYTHON", sys.executable))
        tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
        self.state = bindir / "state.json"
        env = {"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "FAKE_STATE": str(self.state)}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        self.r = new_repo(self)
        self.r.commit("init", {"core/db.py": "X = 1\n"})
        self.r.git("checkout", "-q", "-b", "feat/S2.1-pr")
        self.r.commit("T2.1.1 use db", {"api/app.py": "import core.db\n"})
        self.set_state(body="My PR text.\r\n\r\nMore text.", base="main", head="feat/S2.1-pr")

    def sha(self, rev, repo=None):
        return (repo or self.r).git("rev-parse", rev).strip()

    def set_state(self, **kw):
        if "base" in kw:
            kw.setdefault("base_sha", self.sha("main"))
            kw.setdefault("head_sha", self.sha("feat/S2.1-pr"))
        self.state.write_text(json.dumps(kw))

    def get_state(self):
        return json.loads(self.state.read_text())

    def run_cli(self, *args):
        with chdir(self.r.path):
            return quiet(cli.main, [self.CMD, *args])

    def test_dod_run_twice(self):
        code, out, err = self.run_cli("7")
        self.assertEqual(code, 0, err)
        self.assertRegex(out, r"^(PR|MR) #7 updated · vchange main\.\.\.feat/S2\.1-pr: 1 files")
        self.assertIn("Tickets: S2.1, T2.1.1", out)
        s = self.get_state()
        self.assertTrue(s["body"].startswith("My PR text.\r\n\r\nMore text.\n\n" + hosts.START))
        self.assertIn(f'{C("api")} -->|"1"| {C("core")}', s["body"])
        code, out, _ = self.run_cli("7")
        self.assertIn("#7 unchanged", out)
        s = self.get_state()
        self.assertEqual(s["edits"], 1)
        self.assertEqual(s["body"].count(hosts.START), 1)

    def test_dry_run_and_range(self):
        code, out, _ = self.run_cli("7", "--dry-run", "--range", "main..HEAD")
        self.assertEqual(code, 0)
        first, rest = out.split("\n", 1)  # review #11: line 1 is the summary, then the body
        self.assertRegex(first, r"^(PR|MR) #7 dry run · vchange main\.\.HEAD: 1 files")
        self.assertTrue(rest.startswith("My PR text."))
        self.assertNotIn("edits", self.get_state())

    def test_head_by_sha_not_by_branch_name(self):  # review #3
        self.r.git("checkout", "-q", "main")
        code, out, err = self.run_cli("7", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("vchange main...feat/S2.1-pr: 1 files", out)
        # (a) fork PR whose head branch is also called main
        self.set_state(body="", base="main", head="main")
        code, out, err = self.run_cli("7", "--dry-run")
        self.assertIn(f"vchange main...{self.sha('feat/S2.1-pr')[:7]}: 1 files", out)
        # (b)(c) local head branch has unpushed commits: not in the PR, not in the diagram
        self.r.git("checkout", "-q", "feat/S2.1-pr")
        self.r.commit("local only", {"web/ui.py": "x\n"})
        self.set_state(body="", base="main", head="feat/S2.1-pr", head_sha=self.sha("HEAD~1"))
        code, out, err = self.run_cli("7", "--dry-run")
        self.assertIn("1 files", out)
        self.assertNotIn("web/ui.py", out)

    def test_fetch_missing_head(self):
        o = new_repo(self, branch="tmp")
        o.git("fetch", "-q", str(self.r.path), "main:main")
        o.git("checkout", "-q", "-b", "pr", "main")
        o.commit("remote only", {"remote/x.py": "x\n"})
        ref = "refs/pull/7/head" if self.TOOL == "gh" else "refs/merge-requests/7/head"
        o.git("update-ref", ref, "pr")
        o.git("checkout", "-q", "main")
        o.git("branch", "-q", "-D", "pr")
        self.r.git("remote", "add", "origin", str(o.path))
        sha = self.sha(ref, o)
        self.assertFalse(cli.gitio.exists(sha, str(self.r.path)))
        self.set_state(body="", base="main", head="pr", head_sha=sha)
        code, out, err = self.run_cli("7", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("remote/x.py", out)

    def test_same_commit_refused(self):
        self.set_state(body="", base="main", head="feat/S2.1-pr", head_sha=self.sha("main"))
        code, _, err = self.run_cli("7")
        self.assertEqual(code, 1)
        self.assertIn("same commit", err)
        self.assertNotIn("edits", self.get_state())

    def test_errors(self):
        self.assertEqual(self.run_cli()[0], 2)
        self.assertEqual(self.run_cli("x7")[0], 2)
        self.assertEqual(self.run_cli("7", "--range")[0], 2)
        self.set_state(body="", base="main", head="gone", head_sha="0" * 40)
        code, _, err = self.run_cli("7")
        self.assertEqual(code, 1)
        self.assertIn("not found locally", err)
        self.set_state(fail=True)
        code, _, err = self.run_cli("7")
        self.assertEqual((code, err.count("\n")), (1, 1))
        self.assertIn("HTTP 404", err)


class FakeGlab(Fake):
    TOOL = "glab"
    CMD = "mr"


if __name__ == "__main__":
    unittest.main()
