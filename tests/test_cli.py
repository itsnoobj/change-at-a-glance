"""Tests for the `vchange` CLI (skill/scripts/vchange)."""
import os, subprocess, sys, unittest
from unittest import mock

from _util import SCRIPTS, chdir, load_cli, new_repo, quiet
from to_mermaid import comp_id as C

cli = load_cli()


class Base(unittest.TestCase):
    def setUp(self):
        self.r = new_repo(self)
        self.r.commit("init", {"README": "r\n"})
        self.r.commit("one", {"api/x.py": "x\ny\n"})
        self.r.commit("two", {"lib/y.js": "z\n", "lib/b.bin": b"\x00\x01"})
        self.r.commit("three", {"api/x.py": "x\ny\nq\n"}, rename=[("lib/y.js", "lib/z.js")])

    def run_cli(self, *args):
        with chdir(self.r.path):
            return quiet(cli.main, list(args))


class Diff(Base):
    def test_dod_s1_1(self):
        code, out, err = self.run_cli("diff", "HEAD~3..HEAD")
        self.assertEqual(code, 0, err)
        self.assertNotIn("```mermaid", out)  # S7.1: no import edge, so no diagram
        self.assertIn("Not in diagram (no imports to or from other components): api +3 \u22120 · lib +1 \u22120\n", out)
        self.assertNotIn("subgraph", out)
        self.assertNotIn("| component | file |", out)  # S9.4: diff = the PR body, no file table
        self.assertIn("<details><summary>File flow</summary>\n\nNo import edges between these files.\n\n"
                      "Not in diagram (no imports): api/x.py +3 \u22120 · lib/b.bin +0 \u22120 · lib/z.js +1 \u22120\n", out)
        self.assertTrue(out.endswith("\n</details>\n"))
        self.assertTrue(out.startswith("vchange HEAD~3..HEAD: 3 files"))

    def test_deterministic(self):
        a = self.run_cli("diff", "HEAD~3..HEAD")[1]
        b = self.run_cli("diff", "HEAD~3..HEAD")[1]
        self.assertEqual(a, b)

    def test_default_range(self):
        self.r.git("checkout", "-q", "-b", "feat")
        self.r.commit("f", {"new/a.py": "a\n"})
        code, out, _ = self.run_cli("diff")
        self.assertEqual(code, 0)
        self.assertIn("main...HEAD", out)
        self.assertIn("new/a.py", out)

    def test_errors(self):
        self.assertEqual(self.run_cli("diff", "nope..HEAD")[0], 1)
        code, _, err = self.run_cli("diff", "HEAD")
        self.assertEqual(code, 2)
        self.assertEqual(err.count("\n"), 1)
        self.assertEqual(self.run_cli("diff", "a..b", "c..d")[0], 2)
        self.assertEqual(self.run_cli("bogus")[0], 2)

    def test_help(self):
        code, out, _ = self.run_cli("--help")
        self.assertEqual(code, 0)
        self.assertIn("vchange diff", out)

    def test_broken_pipe_is_quiet(self):  # review #10: `vchange diff | head -1`
        p = subprocess.Popen([sys.executable, str(SCRIPTS / "vchange"), "diff", "HEAD~3..HEAD"],
                             cwd=self.r.path, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p.stdout.close()  # no reader: the first write raises EPIPE
        err = p.stderr.read()
        self.assertEqual((p.wait(), err), (0, b""))
        p.stderr.close()

    def test_entry_broken_pipe(self):
        with mock.patch.object(cli, "main", side_effect=BrokenPipeError), \
                mock.patch.object(cli.os, "dup2") as dup2, mock.patch.object(cli.os, "open", return_value=99):
            self.assertEqual(cli.entry(), 0)
        dup2.assert_called_once_with(99, sys.stdout.fileno())
        with mock.patch.object(cli, "main", return_value=2):
            self.assertEqual(cli.entry(), 2)

    def test_subprocess_entry(self):
        p = subprocess.run([sys.executable, str(SCRIPTS / "vchange"), "diff", "HEAD~1..HEAD"],
                           cwd=self.r.path, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Not in diagram (no imports to or from other components): api +1 \u22120", p.stdout)


class Report(Base):
    def folder(self):
        sha = lambda r: self.r.git("rev-parse", r).strip()[:7]
        return self.r.path / ".vchange" / f"{sha('HEAD~3')}...{sha('HEAD')}"

    def test_dod_s5_3(self):  # one file, byte-identical twice, git status clean
        with mock.patch.object(cli, "Popen") as popen:
            code, out, err = self.run_cli("report", "HEAD~3...HEAD")
        self.assertEqual(code, 0, err)
        popen.assert_not_called()
        first, arch = out.splitlines()
        self.assertTrue(first.startswith("vchange HEAD~3...HEAD: 3 files"), first)
        self.assertEqual(arch, str(self.folder() / "arch.md"))
        self.assertEqual(sorted(p.name for p in self.folder().iterdir()), ["arch.md"])  # S6.3: no files.html
        with open(arch, "rb") as f:
            a1 = f.read()
        md = a1.decode()
        self.assertTrue(md.startswith(first + "\nLegend: "))
        self.assertIn("\nNot in diagram (no imports to or from other components): api +3 \u22120", md)
        self.assertIn("\n| component | file | +/− |\n", md)  # S6.3: the file table is in arch.md
        self.assertEqual(self.r.git("status", "--porcelain"), "")
        self.run_cli("report", "HEAD~3...HEAD")
        with open(arch, "rb") as f:
            self.assertEqual(f.read(), a1)
        exclude = (self.r.path / ".git" / "info" / "exclude").read_text()
        self.assertEqual(exclude.splitlines().count(".vchange/"), 1)

    def test_exclude_appends_on_new_line(self):
        ex = self.r.path / ".git" / "info" / "exclude"
        ex.write_text("*.log")
        with chdir(self.r.path):
            cli.gitio.exclude(".vchange/")
        self.assertEqual(ex.read_text(), "*.log\n.vchange/\n")
        ex.unlink()
        ex.parent.rmdir()
        with chdir(self.r.path):
            cli.gitio.exclude(".vchange/")
        self.assertEqual(ex.read_text(), ".vchange/\n")

    def test_open_flag_is_gone(self):  # S6.3: no files.html to open in the browser
        with mock.patch.object(cli, "Popen") as popen:
            self.assertEqual(self.run_cli("report", "HEAD~3...HEAD", "--open")[0], 2)
        popen.assert_not_called()

    def test_mo_flag(self):  # review #29: mo only with --mo, detached, stdin from DEVNULL
        with mock.patch.object(cli, "Popen") as popen, mock.patch.object(cli.shutil, "which", return_value="/bin/mo"):
            code, out, _ = self.run_cli("report", "HEAD~3...HEAD", "--mo")
        self.assertEqual(code, 0)
        arch = out.splitlines()[1]
        self.assertEqual([c[0][0] for c in popen.call_args_list], [["/bin/mo", arch]])
        kw = popen.call_args.kwargs
        self.assertEqual((kw["stdin"], kw["stdout"], kw["stderr"], kw["start_new_session"]),
                         (cli.DEVNULL, cli.DEVNULL, cli.DEVNULL, True))
        with mock.patch.object(cli, "Popen") as popen, mock.patch.object(cli.shutil, "which", return_value=None):
            code, out, err = self.run_cli("report", "HEAD~3...HEAD", "--mo")
        self.assertEqual((code, len(out.splitlines())), (0, 2))
        self.assertEqual(err, "vchange: mo is not on PATH; arch.md not opened\n")
        popen.assert_not_called()
        with mock.patch.object(cli, "Popen", side_effect=OSError), \
                mock.patch.object(cli.shutil, "which", return_value="/bin/mo"):
            self.assertEqual(self.run_cli("open", "HEAD~1..HEAD")[0], 0)

    def test_open_is_report_mo(self):  # S6.3: open shows arch.md in mo, else prints the path
        with mock.patch.object(cli, "Popen") as popen, mock.patch.object(cli.shutil, "which", return_value="/bin/mo"):
            code, out, _ = self.run_cli("open", "HEAD~3...HEAD")
        self.assertEqual([c[0][0] for c in popen.call_args_list], [["/bin/mo", out.splitlines()[1]]])
        with mock.patch.object(cli, "Popen") as popen, mock.patch.object(cli.shutil, "which", return_value=None):
            code, out, err = self.run_cli("open", "HEAD~3...HEAD")
        self.assertEqual((code, out.splitlines()[1]), (0, str(self.folder() / "arch.md")))
        self.assertIn("mo is not on PATH", err)
        popen.assert_not_called()
        with mock.patch.object(cli, "Popen") as popen, mock.patch.object(cli.shutil, "which", return_value="/bin/mo"):
            code, out, _ = self.run_cli("open", "HEAD~3...HEAD", "--no-open")
        self.assertEqual((code, len(out.splitlines())), (0, 2))
        popen.assert_not_called()

    def test_clean(self):  # review #30: --clean removes the old report folders, only with the flag
        with mock.patch.object(cli, "Popen"):
            old = self.run_cli("report", "HEAD~3...HEAD~1")[1].splitlines()[1]
            self.run_cli("report", "HEAD~2...HEAD")
            root = self.r.path / ".vchange"
            (root / "notes").mkdir()
            (root / "keep.txt").write_text("k")
            (root / "ccccccc...ddddddd").write_text("a file, not a report folder")
            os.symlink(self.r.path, root / "aaaaaaa...bbbbbbb")
            self.assertEqual(len(list(root.iterdir())), 6)
            code, out, err = self.run_cli("report", "HEAD~3...HEAD", "--clean")
        self.assertEqual(code, 0, err)
        self.assertEqual(len(out.splitlines()), 2)
        self.assertEqual(err, "vchange: removed 3 old report folders\n")
        self.assertEqual(sorted(p.name for p in root.iterdir()), sorted([self.folder().name, "ccccccc...ddddddd", "keep.txt", "notes"]))
        self.assertFalse(os.path.exists(old))
        self.assertTrue((self.r.path / "README").exists())  # the link is removed, not followed
        with mock.patch.object(cli, "Popen"):
            code, _, err = self.run_cli("report", "HEAD~3...HEAD", "--clean")
        self.assertEqual((code, err), (0, ""))

    def test_errors_and_default(self):
        self.assertEqual(self.run_cli("report", "a..b", "c..d")[0], 2)
        self.assertEqual(self.run_cli("open", "a..b", "c..d")[0], 2)
        self.assertEqual(self.run_cli("report", "nope...HEAD")[0], 1)
        self.r.git("checkout", "-q", "-b", "x")
        self.r.commit("x", {"n/a.py": "a\n"})
        code, out, _ = self.run_cli("report")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("vchange main...HEAD: 1 files"))


class Edges(unittest.TestCase):
    def test_dod_s1_2(self):
        r = new_repo(self)
        r.commit("init", {"b/lib.py": "def f(): pass\n", "a/__init__.py": ""})
        r.commit("use b", {"a/app.py": "from b.lib import f\n"})
        with chdir(r.path):
            code, out, err = quiet(cli.main, ["diff", "HEAD~1..HEAD"])
        self.assertEqual(code, 0, err)
        self.assertIn("```mermaid\n%%{init: {\"flowchart\": {\"useMaxWidth\": false}}}%%\nflowchart TD\n", out)
        self.assertIn(f'{C("a")} -->|"1"| {C("b")}', out)
        self.assertIn(f'{C("b")}["b"]', out)


    def test_dod_s1_3(self):
        r = new_repo(self)
        r.commit("init", {"core/db.py": "X = 1\n", "api/app.py": "import core.db\n",
                          "old/legacy.py": "import core.db\n"})
        r.commit("change", {"web/ui.py": "import api.app\n", "api/app.py": "import core.db\nY = 2\n"},
                 delete=["old/legacy.py"])
        with chdir(r.path):
            code, out, err = quiet(cli.main, ["diff", "HEAD~1..HEAD"])
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        edges = [l.strip() for l in lines if ("-->" in l or "-.->" in l) and l.strip().startswith("c_")]
        self.assertEqual(edges, [f'{C("api")} -->|"1"| {C("core")}', f'{C("old")} -.->|"1"| {C("core")}',
                                 f'{C("web")} -->|"1"| {C("api")}'])
        self.assertIn("  linkStyle 1 stroke:#dc2626,stroke-width:2px", lines)
        self.assertIn("  linkStyle 2 stroke:#059669,stroke-width:2px", lines)
        self.assertIn(f"class {C('web')} added", out)
        self.assertIn(f"class {C('old')} removed", out)
        self.assertIn(f"class {C('core')} unchanged", out)
        self.assertIn("components 1 changed, 1 added, 1 removed · edges +1 \u22121", lines[0])
        self.assertEqual(lines[1:4], ["", "### Architecture", ""])  # S9.4: the same as the PR body
        self.assertNotIn("| component | file |", out)


    def test_dod_s1_4(self):
        r = new_repo(self)
        r.commit("init", {"src/api/v1.py": "import src.db.store\n", "src/db/store.py": ""})
        r.commit("two", {"src/api/v2.py": "from src.db import store\n"})
        (r.path / "arch.map").write_text("# components\napi: src/api/**\ndb: src/db/**\n")
        with chdir(r.path):
            code, out, err = quiet(cli.main, ["diff", "HEAD~1..HEAD"])
        self.assertEqual(code, 0, err)
        self.assertIn(f'{C("api")}["api · 1 file +1 \u22120"]', out)
        self.assertIn(f'{C("api")} -->|"1→2"| {C("db")}', out)  # S7.1: count changed
        self.assertIn("  linkStyle 0 stroke:#d97706,stroke-width:2px", out)
        self.assertNotIn('"src"', out)
        (r.path / "arch.map").write_text("no colon here\n")
        with chdir(r.path):
            code, _, err = quiet(cli.main, ["diff", "HEAD~1..HEAD"])
        self.assertEqual((code, err), (2, "vchange: arch.map line 1: expected 'component: glob, glob'\n"))


    def test_dod_s1_5(self):
        r = new_repo(self)
        r.commit("init", {"a/x.py": ""})
        r.commit("T1.1.1 add reader", {"a/x.py": "x\n"})
        with chdir(r.path):
            code, out, _ = quiet(cli.main, ["diff", "HEAD~1..HEAD"])
        self.assertIn("Tickets: T1.1.1", out.splitlines()[0])


class CI(unittest.TestCase):
    def test_smoke_step_can_fail(self):  # review #15: `x | head -1` hides a crash of x
        ci = (SCRIPTS.parent.parent / ".github" / "workflows" / "test.yml").read_text()
        for line in ci.splitlines():
            if "| head" in line:
                self.assertIn("set -o pipefail", line)


if __name__ == "__main__":
    unittest.main()
