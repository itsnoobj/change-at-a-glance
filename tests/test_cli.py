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
        self.assertIn("```mermaid\nflowchart LR\n", out)
        self.assertIn(f'{C("api")}["api · 1 file +3 \u22120"]', out)
        self.assertNotIn("subgraph", out)
        self.assertIn("| api | `api/x.py` | +3 \u22120 |", out)  # S5: file table under the diagram
        self.assertIn("| lib | `lib/b.bin` | binary |", out)
        self.assertIn("| lib | `lib/z.js` | +1 \u22120 |", out)
        self.assertTrue(out.endswith("|\n"))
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
        self.assertIn("flowchart LR", p.stdout)


class Open(Base):
    def test_no_open(self):
        with mock.patch.object(cli, "Popen") as popen:
            code, out, err = self.run_cli("open", "HEAD~3..HEAD", "--no-open")
        self.assertEqual(code, 0, err)
        path = str(self.r.path / ".git" / "vchange.view.html")  # review #17: not in the work tree
        self.assertEqual(self.r.git("status", "--porcelain"), "")
        first, second = out.splitlines()  # review #11: line 1 is the summary for every command
        self.assertTrue(first.startswith("vchange HEAD~3..HEAD: 3 files"), first)
        self.assertEqual(second, path)
        self.assertIn('<div class="grid">', open(path).read())
        popen.assert_not_called()

    def test_opens_browser(self):
        for plat, tool in (("darwin", "open"), ("linux", "xdg-open")):
            with mock.patch.object(cli, "Popen") as popen, mock.patch.object(sys, "platform", plat):
                code, out, _ = self.run_cli("open", "HEAD~1..HEAD")
            self.assertEqual(code, 0)
            self.assertEqual(popen.call_args[0][0], [tool, out.splitlines()[1]])
        with mock.patch.object(cli, "Popen", side_effect=OSError):
            self.assertEqual(self.run_cli("open", "HEAD~1..HEAD")[0], 0)

    def test_open_errors(self):
        self.assertEqual(self.run_cli("open", "a..b", "c..d")[0], 2)
        self.r.git("checkout", "-q", "-b", "x")
        with mock.patch.object(cli, "Popen"):
            code, out, _ = self.run_cli("open", "--no-open")
        self.assertEqual(code, 0)


class Edges(unittest.TestCase):
    def test_dod_s1_2(self):
        r = new_repo(self)
        r.commit("init", {"b/lib.py": "def f(): pass\n", "a/__init__.py": ""})
        r.commit("use b", {"a/app.py": "from b.lib import f\n"})
        with chdir(r.path):
            code, out, err = quiet(cli.main, ["diff", "HEAD~1..HEAD"])
        self.assertEqual(code, 0, err)
        self.assertIn(f"{C('a')} --> {C('b')}", out)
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
        edges = [l.strip() for l in lines if "-->" in l or "-.->" in l]
        self.assertEqual(edges, [f"{C('api')} --> {C('core')}", f"{C('old')} -.-> {C('core')}",
                                 f"{C('web')} --> {C('api')}"])
        self.assertIn("  linkStyle 1 stroke:#dc2626,stroke-width:2px", lines)
        self.assertIn("  linkStyle 2 stroke:#059669,stroke-width:2px", lines)
        self.assertIn(f"class {C('web')} added", out)
        self.assertIn(f"class {C('old')} removed", out)
        self.assertIn(f"class {C('core')} unchanged", out)
        self.assertIn("components 1 changed, 1 added, 1 removed · edges +1 \u22121", lines[0])
        self.assertTrue(lines[1].startswith("Legend: green = added"))


    def test_dod_s1_4(self):
        r = new_repo(self)
        r.commit("init", {"src/api/v1.py": "import src.db.store\n", "src/db/store.py": ""})
        r.commit("two", {"src/api/v2.py": "from src.db import store\n"})
        (r.path / "arch.map").write_text("# components\napi: src/api/**\ndb: src/db/**\n")
        with chdir(r.path):
            code, out, err = quiet(cli.main, ["diff", "HEAD~1..HEAD"])
        self.assertEqual(code, 0, err)
        self.assertIn(f'{C("api")}["api · 1 file +1 \u22120"]', out)
        self.assertIn(f"{C('api')} --> {C('db')}", out)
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
        ci = (SCRIPTS.parent.parent / ".github" / "workflows" / "ci.yml").read_text()
        for line in ci.splitlines():
            if "| head" in line:
                self.assertIn("set -o pipefail", line)


if __name__ == "__main__":
    unittest.main()
