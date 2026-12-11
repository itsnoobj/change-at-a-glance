"""Tests for the `vchange` CLI (skill/scripts/vchange)."""
import subprocess, sys, unittest

from _util import SCRIPTS, chdir, load_cli, new_repo, quiet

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
        self.assertIn('subgraph c_api["api"]', out)
        self.assertIn('"api/x.py +3 −0"', out)
        self.assertIn('"lib/b.bin binary"', out)
        self.assertTrue(out.endswith("```\n"))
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

    def test_subprocess_entry(self):
        p = subprocess.run([sys.executable, str(SCRIPTS / "vchange"), "diff", "HEAD~1..HEAD"],
                           cwd=self.r.path, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("flowchart LR", p.stdout)


class Edges(unittest.TestCase):
    def test_dod_s1_2(self):
        r = new_repo(self)
        r.commit("init", {"b/lib.py": "def f(): pass\n", "a/__init__.py": ""})
        r.commit("use b", {"a/app.py": "from b.lib import f\n"})
        with chdir(r.path):
            code, out, err = quiet(cli.main, ["diff", "HEAD~1..HEAD"])
        self.assertEqual(code, 0, err)
        self.assertIn("c_a --> c_b", out)
        self.assertIn('c_b["b"]', out)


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
        self.assertEqual(edges, ["c_api --> c_core", "c_old -.-> c_core", "c_web --> c_api"])
        self.assertIn("  linkStyle 1 stroke:#dc2626,stroke-width:2px", lines)
        self.assertIn("  linkStyle 2 stroke:#059669,stroke-width:2px", lines)
        self.assertIn("class c_web,", out)
        self.assertRegex(out, r"class c_old,f_[0-9a-f]+ removed")
        self.assertIn("class c_core unchanged", out)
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
        self.assertIn('subgraph c_api["api"]', out)
        self.assertIn("c_api --> c_db", out)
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


if __name__ == "__main__":
    unittest.main()
