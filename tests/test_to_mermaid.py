"""Tests for to_mermaid.py."""
import unittest

import to_mermaid as tm


def f(path, a=1, d=0, old=None, comp=None, status="changed"):
    return {"path": path, "old": old or path, "added": a, "deleted": d,
            "component": comp or path.split("/")[0], "status": status}


def model(files, nodes=None, edges=None):
    comps = {}
    for x in files:
        comps.setdefault(x["component"], []).append(x)
    nodes = nodes if nodes is not None else {c: "changed" for c in comps}
    return {"range": "x..y", "files": files, "components": comps,
            "diff": {"nodes": nodes, "edges": edges or {}}}


class Render(unittest.TestCase):
    def test_label_escapes(self):
        self.assertEqual(tm.label('a"b#c<d>[x]{y}(z)'), '"a#quot;b#35;c#lt;d#gt;[x]{y}(z)"')

    def test_ids(self):
        self.assertEqual(tm.comp_id("api"), "c_api")
        self.assertRegex(tm.comp_id("(root)"), r"^c__root__[0-9a-f]{6}$")
        self.assertNotEqual(tm.comp_id("a-b"), tm.comp_id("a_b"))
        self.assertRegex(tm.file_id("a/b.py"), r"^f_[0-9a-f]{10}$")

    def test_cap_and_rename(self):
        files = [f(f"a/{i:02}.py", comp="a") for i in range(11)]
        files.append(f("a/new.py", old="a/old.py", comp="a"))
        out = tm.render(model(files))
        self.assertEqual(out.count("    f_"), 8)
        self.assertIn('c_a_more["… +4 more files"]', out)
        files2 = [files[-1]]
        out2 = tm.render(model(files2))
        self.assertIn("a/old.py \u2192 a/new.py\u00a0+1\u00a0\u22120", out2)

    def test_empty(self):
        out = tm.markdown(model([]))
        self.assertIn('empty["no changes"]', out)
        self.assertIn("0 files +0 \u22120", out)

    def test_colors_and_edges(self):
        files = [f("a/x.py", status="added"), f("b/y.py", status="removed")]
        nodes = {"a": "added", "b": "removed", "c": "unchanged", "d": "changed"}
        edges = {("a", "c"): "added", ("b", "c"): "removed", ("d", "c"): "unchanged"}
        out = tm.render(model(files, nodes, edges))
        self.assertIn("classDef added fill:#d1fae5,stroke:#059669", out)
        self.assertIn("  c_a --> c_c\n  c_b -.-> c_c\n  c_d --> c_c\n", out)
        self.assertIn("linkStyle 0 stroke:#059669", out)
        self.assertIn("linkStyle 1 stroke:#dc2626", out)
        self.assertNotIn("linkStyle 2", out)
        self.assertIn('  c_c["c"]', out)
        self.assertIn(f"class c_a,{tm.file_id('a/x.py')} added", out)
        self.assertIn("class c_c unchanged", out)


if __name__ == "__main__":
    unittest.main()
