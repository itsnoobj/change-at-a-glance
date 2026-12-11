"""Tests for to_c4.py: the C4-style component diagram (S9.2)."""
import re, unittest

from _util import chdir, new_repo
import change
import graph
import to_c4
import to_mermaid as tm

MODEL = """system app | app
person dev | Developer | Person
external db | Database | External | db
external gh | GitHub | External: gh
component cli | CLI · app | Component: Python | cli/** | Parses <args> & runs
component core | Core | Component | core/** | Does the work
component pub | Publisher | Component | pub/** | Posts the result
component old | Old part | Component | old/** | Gone soon
component tests | Tests | Tests | tests/** |
component docs | Docs | Docs | docs/**, README.md |
edge dev -> cli | runs app
edge cli -> core | calls
edge cli -> pub | publishes
edge core -> db | stores
edge pub -> gh | posts PR
edge old -> gh | old post
"""


def f(path, comp, a=1, d=0, status="changed"):
    return {"path": path, "old": path, "added": a, "deleted": d, "component": comp, "status": status}


def ch_of(files, nodes, edges, model=MODEL):
    comps = {}
    for x in files:
        comps.setdefault(x["component"], []).append(x)
    return {"range": "x...y", "files": files, "components": comps, "tickets": [],
            "model": graph.parse_model(model),
            "diff": {"nodes": nodes, "edges": edges, "counts": {e: (1, 1) for e in edges}}}


def sample():
    files = [f("cli/main.py", "cli", 61, 3), f("pub/p.py", "pub", 65, 0, "added"),
             f("tests/t.py", "tests", 9), f("README.md", "docs", 2, 2)]
    nodes = {"cli": "changed", "pub": "added", "core": "unchanged", "tests": "changed", "docs": "changed"}
    edges = {("cli", "pub"): "added", ("cli", "core"): "unchanged", ("tests", "cli"): "unchanged"}
    return ch_of(files, nodes, edges)


C = tm.comp_id


class Render(unittest.TestCase):
    def test_boxes(self):
        out = to_c4.render(sample())
        self.assertTrue(out.startswith("flowchart TD\n"))
        self.assertIn(f'  {C("cli")}["<b>CLI</b> · app<br/><small>[Component: Python]</small>'
                      '<br/>Parses #lt;args#gt; #38; runs<br/><b>+61 −3</b>"]', out)
        self.assertIn(f'  {C("pub")}["<b>Publisher</b> · NEW<br/><small>[Component]</small>'
                      '<br/>Posts the result<br/><b>+65 −0</b>"]', out)
        self.assertIn(f'  {C("core")}["<b>Core</b><br/><small>[Component]</small><br/>Does the work"]', out)
        dev, gh = tm.node_id("p_", "dev"), tm.node_id("x_", "gh")
        self.assertIn(f'  {dev}(["<b>Developer</b><br/><small>[Person]</small>"])', out)
        self.assertIn(f'  {gh}["<b>GitHub</b><br/><small>[External: gh]</small>"]', out)
        self.assertIn(f'  subgraph {tm.node_id("s_", "app")}["app · [Software System]"]', out)
        for c in ("tests", "docs", "old"):  # hidden types; old has no change
            self.assertNotIn(C(c), out)
        self.assertIn(tm.node_id("x_", "db"), out)  # core is a grey neighbour: its external stays

    def test_edges(self):
        out = to_c4.render(sample())
        dev, gh, db = tm.node_id("p_", "dev"), tm.node_id("x_", "gh"), tm.node_id("x_", "db")
        lines = [l for l in out.splitlines() if re.match(r"  \w+ (-->|==>|-\.->)", l)]
        self.assertEqual(lines, [f'  {dev} -->|"runs app"| {C("cli")}',
                                 f'  {C("cli")} -->|"calls"| {C("core")}',
                                 f'  {C("cli")} ==>|"NEW: publishes"| {C("pub")}',
                                 f'  {C("core")} -->|"stores"| {db}',
                                 f'  {C("pub")} ==>|"NEW: posts PR"| {gh}'])
        self.assertIn("  linkStyle 2,4 stroke:#059669,stroke-width:3px", out)
        self.assertIn(f"  class {dev} person", out)
        self.assertIn(f"  class {db},{gh} ext", out)
        self.assertIn("classDef ext fill:#6b7280,stroke:#374151,color:#ffffff", out)
        for line in out.splitlines():  # dark mode: every class sets a text color
            if line.startswith("  classDef"):
                self.assertIn("color:#", line)

    def test_removed_and_unlabelled(self):
        files = [f("old/o.py", "old", 0, 9, "removed"), f("core/c.py", "core", 3, 1)]
        nodes = {"old": "removed", "core": "changed", "x": "added"}
        edges = {("old", "core"): "removed", ("core", "x"): "added"}
        out = to_c4.render(ch_of(files, nodes, edges))
        gh, db = tm.node_id("x_", "gh"), tm.node_id("x_", "db")
        self.assertIn(f'{C("old")}["<b>Old part</b> · REMOVED', out)
        self.assertIn(f'  {C("old")} -.->|"REMOVED: old post"| {gh}', out)
        self.assertIn(f'  {C("old")} -.->|"REMOVED: 1 import"| {C("core")}', out)
        # S9.5: an import that the model has no edge for says so (was it built the right way?)
        self.assertIn(f'  {C("core")} ==>|"NEW: 1 import · not in model"| {C("x")}', out)
        self.assertIn(f'  {C("core")} -->|"stores"| {db}', out)
        self.assertIn(f'  {db}[("<b>Database</b><br/><small>[External]</small>")]', out)
        self.assertIn(f'  {C("x")}["<b>x</b> · NEW<br/><small>[Component]</small>"]', out)  # not in the model
        self.assertIn("class " + C("old") + " removed", out)

    def test_changed_box_with_no_edge_stays(self):
        files = [f("core/c.py", "core", 3, 1)]
        out = to_c4.render(ch_of(files, {"core": "changed"}, {}))
        self.assertIn(C("core"), out)

    def test_markdown(self):
        md = tm.components_md(sample(), tm.fit(sample()))
        self.assertTrue(md.startswith(to_c4.KEY + "\n\n```mermaid\n" + tm.INIT + "\nflowchart TD\n"))
        self.assertIn("\n```\n\nNot in diagram (tests, docs): Tests +9 −0 · Docs +2 −2\n", md)
        empty = ch_of([f("tests/t.py", "tests")], {"tests": "changed"}, {})
        md = tm.components_md(empty, tm.fit(empty))
        self.assertNotIn("```mermaid", md)
        self.assertIn("No changed component in the architecture model.", md)

    def test_no_model_keeps_old_diagram(self):
        ch = sample()
        ch["model"] = None
        self.assertEqual(tm.fit(ch), tm.render(ch))
        ch["model"] = graph.parse_model("cli: cli/**\n")  # old lines only: no model
        self.assertNotIn("<b>", tm.fit(ch))

    def test_budget(self):
        ch = sample()
        full = tm.fit(ch)
        self.assertEqual(ch["reduced"], "")
        small = tm.fit(ch, budget=len(full) - 1)
        self.assertNotIn(C("core"), small)  # unchanged neighbour hidden first
        self.assertIn("unchanged neighbors hidden", ch["reduced"])
        self.assertEqual(len(tm.EDGE_RE.findall(full)), 5)

    def test_deterministic(self):
        self.assertEqual(to_c4.render(sample()), to_c4.render(sample()))


class Collect(unittest.TestCase):
    def test_model_from_work_tree(self):
        r = new_repo(self)
        r.commit("init", {"cli/main.py": "import core.c\n", "core/c.py": "x = 1\n"})
        r.commit("S1.1 add pub", {"cli/main.py": "import core.c\nimport pub.p\n", "pub/p.py": "y = 2\n"})
        (r.path / "arch.map").write_text(MODEL)
        with chdir(r.path):
            ch = change.collect("HEAD~1...HEAD")
        self.assertEqual(sorted(ch["model"]["components"])[:2], ["cli", "core"])
        out = tm.markdown(ch)
        self.assertIn('==>|"NEW: publishes"|', out)
        self.assertIn('==>|"NEW: posts PR"|', out)
        (r.path / "arch.map").write_text("cli: cli/**\n")
        with chdir(r.path):
            self.assertIsNone(change.collect("HEAD~1...HEAD")["model"])

    def test_model_from_head_if_head_is_not_checked_out(self):  # S9.5: `vchange pr N` from another branch
        r = new_repo(self)
        night = MODEL + "component night | Night jobs | Component | jobs/** | Runs at night\n"
        r.commit("init", {"cli/main.py": "import core.c\n", "core/c.py": "x = 1\n", "arch.map": MODEL})
        r.commit("S1.1 jobs", {"jobs/j.py": "import core.c\n"})
        r.commit("S1.2 night", {"jobs/j.py": "import core.c\nz = 3\n", "arch.map": night})
        r.commit("S1.3 broken map", {"arch.map": "component x\n"})
        r.commit("S1.4 old lines only", {"arch.map": "cli: cli/**\n"})
        r.git("checkout", "-q", "main~4")  # the work tree has the first arch.map: no night component
        with chdir(r.path):
            ch = change.collect("HEAD...main~2")
            self.assertIn("night", ch["model"]["components"])  # the model of the head commit
            self.assertNotIn("jobs/j.py", ch["drift"]["unmapped"])
            self.assertIn("<b>Night jobs</b> · NEW", tm.markdown(ch))
            (r.path / "arch.map").write_text(MODEL + "component wt | WT | Component | wt/** | work tree\n")
            for spec in ("HEAD~0...HEAD", "HEAD...main~1", "HEAD...main"):  # HEAD, a bad map, no model
                self.assertIn("wt", change.collect(spec)["model"]["components"], spec)
            r.git("checkout", "-q", "arch.map")
            with change.Cache() as cache:  # one cache, two models: each graph is built with its own model
                a = change.collect("main~4...main~3", cache=cache)
                b = change.collect("main~3...main~2", cache=cache)
        self.assertEqual(a["diff"]["nodes"].get("jobs"), "added")
        self.assertEqual(b["diff"]["nodes"].get("night"), "changed")
        self.assertNotIn("jobs", b["diff"]["nodes"])
    def test_colocated_test_is_not_an_architecture_edge(self):  # S9.5: core/c_test.py imports pub
        r = new_repo(self)
        r.commit("init", {"cli/main.py": "import core.c\n", "core/c.py": "x = 1\n", "pub/p.py": "y = 2\n",
                          "arch.map": MODEL})
        r.commit("S1.1 test", {"core/c_test.py": "import core.c\nimport pub.p\n", "core/c.py": "x = 2\n"})
        with chdir(r.path):
            ch = change.collect("HEAD~1...HEAD")
            self.assertNotIn(("core", "pub"), ch["diff"]["edges"])
            self.assertNotIn(("core", "pub"), ch["drift"]["unlabelled"])
            (r.path / "arch.map").write_text("")  # no model: the import diagram still counts it
            self.assertEqual(change.collect("HEAD~1...HEAD")["diff"]["edges"].get(("core", "pub")), "added")


if __name__ == "__main__":
    unittest.main()
