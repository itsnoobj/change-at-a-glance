"""Tests for the model drift line and `vchange model` (S9.3)."""
import unittest

from _util import ROOT, chdir, load_cli, new_repo, quiet
import change
import graph
import model_ctx

cli = load_cli()

MAP = """system app | app
person dev | Developer
component cli | CLI | Component | cli/** | Parses args
component core | Core | Component | core/** | Does the work
component tests | Tests | Tests | tests/** |
edge dev -> cli | runs app
edge cli -> core | calls
"""


class Drift(unittest.TestCase):
    def test_drift(self):
        m = graph.parse_model(MAP)
        comp = graph.mapper(m["rules"])
        d = graph.drift(m, ["cli/a.py", "core/b.py", "new/x.py", "README"],
                        {("cli", "core"): 1, ("core", "new"): 2, ("tests", "core"): 3}, comp)
        self.assertEqual(d, {"unmapped": ["README", "new/x.py"], "unlabelled": [("core", "new")]})
        old = graph.parse_model("api: api/**\n" + MAP)
        self.assertEqual(graph.drift(old, ["api/x.py"], {("cli", "api"): 1}, graph.mapper(old["rules"])),
                         {"unmapped": [], "unlabelled": [("cli", "api")]})

    def test_summary_text(self):
        ch = {"range": "a...b", "files": [], "diff": {"nodes": {}, "edges": {}}}
        self.assertNotIn("model:", change.summary(ch)[0])
        ch["drift"] = {"unmapped": [], "unlabelled": []}
        self.assertNotIn("model:", change.summary(ch)[0])
        ch["drift"] = {"unmapped": ["x"], "unlabelled": []}
        self.assertIn(" · model: 1 unmapped files · 0 edges without a label", change.summary(ch)[0])


class Cli(unittest.TestCase):
    def setUp(self):
        self.r = new_repo(self)
        self.r.commit("init", {"cli/main.py": '"""The entry point."""\nimport core.c\n',
                               "core/c.py": "# Core logic.\nSECRET = 42\n", "tests/test_c.py": "import core.c\n",
                               "arch.map": "", "README": "r\n"})
        (self.r.path / "arch.map").write_text(MAP + "component docs | Docs | Docs | arch.map, README |\n")

    def run_cli(self, *args):
        with chdir(self.r.path):
            return quiet(cli.main, list(args))

    def test_new_folder_gives_the_warning(self):  # dod
        code, out, _ = self.run_cli("diff", "HEAD...HEAD")
        self.assertNotIn("model:", out.splitlines()[0])
        self.assertEqual(self.run_cli("model", "--check")[:2], (0, "model: ok\n"))
        self.r.commit("S1.1 new folder", {"plugins/p.py": "import core.c\n"})
        code, out, _ = self.run_cli("diff", "HEAD~1...HEAD")
        self.assertIn(" · model: 1 unmapped files · 1 edges without a label", out.splitlines()[0])
        code, out, _ = self.run_cli("model", "--check")
        self.assertEqual(code, 1)
        self.assertEqual(out, "model: 1 unmapped files · 1 edges without a label\n"
                              "unmapped: plugins/p.py\nno label: plugins -> core\n")

    def test_stale_model_lines_are_notes(self):  # S9.5: a model edge with no import, a component with no files
        (self.r.path / "arch.map").write_text(MAP + "component docs | Docs | Docs | arch.map, README |\n"
                                              "component old | Old | Component | old/** | Gone\n"
                                              "edge core -> cli | calls back\nedge old -> core | reads\n")
        code, out, _ = self.run_cli("model", "--check")
        self.assertEqual((code, out), (0, "model: ok\nnote: no files: old\n"
                                          "note: no import: core -> cli\nnote: no import: old -> core\n"))
        code, out, _ = self.run_cli("model", "--context")
        self.assertIn("## Drift\nnote: no files: old\nnote: no import: core -> cli\n", out)

    def test_no_model(self):
        (self.r.path / "arch.map").write_text("cli: cli/**\n")
        code, out, _ = self.run_cli("model", "--check")
        self.assertEqual(code, 1)
        self.assertIn("no model", out)
        code, out, _ = self.run_cli("diff", "HEAD...HEAD")
        self.assertNotIn("model:", out)

    def test_context(self):
        code, out, _ = self.run_cli("model", "--context")
        self.assertEqual(code, 0)
        self.assertIn("## Folders\n(root) 2 · cli/ 1 · core/ 1 · tests/ 1\n", out)
        self.assertIn("cli/main.py: The entry point.\n", out)
        self.assertIn("core/c.py: Core logic.\n", out)
        self.assertNotIn("tests/test_c.py:", out)  # test files are counted, not listed
        self.assertIn("cli -> core: core.c (label: calls)\n", out)
        self.assertNotIn("tests -> core", out)
        self.assertIn("component cli | CLI | Component | cli/** | Parses args\n", out)
        self.assertIn("## Drift\nnone\n", out)
        self.assertNotIn("SECRET", out)  # no file contents
        self.assertEqual(out, self.run_cli("model", "--context")[1])  # deterministic

    def test_big_folder_is_split(self):  # S9.5: a repo with one src/ folder gave one component
        self.addCleanup(setattr, model_ctx, "MIN_SPLIT", model_ctx.MIN_SPLIT)
        model_ctx.MIN_SPLIT = 6
        files = {f"src/app/ui/v{i}.py": "import src.app.data.d0\n" for i in range(8)}
        files.update({f"src/app/data/d{i}.py": f'"""Data {i}."""\n' for i in range(4)})
        files.update({"src/app/main.py": "import src.app.ui.v0\n", "src/x.py": ""})
        self.r.commit("big", files)
        (self.r.path / "arch.map").write_text("")
        code, out, _ = self.run_cli("model", "--context")
        self.assertIn("## Folders\n(root) 2 · cli/ 1 · core/ 1 · src/ 1 · src/app/ 1 · src/app/data/ 4"
                      " · src/app/ui/ 8 · tests/ 1\n", out)
        self.assertIn("src/app/ -> src/app/ui/: src.app.ui.v0\n", out)
        self.assertIn("src/app/ui/ -> src/app/data/: src.app.data.d0\n", out)
        model_ctx.MAX_SOURCES = 6  # more source files than the cap: each folder gets its share
        self.addCleanup(setattr, model_ctx, "MAX_SOURCES", 150)
        out = self.run_cli("model", "--context")[1]
        self.assertIn("src/app/data/d0.py: Data 0.\n", out)
        self.assertIn("src/app/ui/v0.py\n", out)

    def test_usage(self):
        self.assertEqual(self.run_cli("model")[0], 2)
        self.assertEqual(self.run_cli("model", "--check", "--context")[0], 2)

    def test_this_repo_context_is_small(self):  # dod: under 8,000 chars
        with chdir(ROOT):
            code, out, _ = quiet(cli.main, ["model", "--context"])
        self.assertEqual(code, 0)
        self.assertLess(len(out), 8000)
        self.assertIn("## Drift\nnone\n", out)


if __name__ == "__main__":
    unittest.main()
