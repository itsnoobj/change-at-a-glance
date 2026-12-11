"""Tests for to_mermaid.py."""
import glob, os, re, shutil, subprocess, tempfile, unittest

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
        self.assertEqual(tm.label("`x`.py & a\nb"), '"#96;x#96;.py #38; a#10;b"')  # review #4
        self.assertEqual(tm.label("a|b"), '"a#124;b"')  # safe in an edge label

    def test_ids(self):
        for name in ("api", "(root)", "a-b", "a_b", "pay", "pay_more"):
            self.assertRegex(tm.comp_id(name), r"^c_[0-9a-f]{10}$")
        self.assertNotEqual(tm.comp_id("a-b"), tm.comp_id("a_b"))

    def test_component_nodes_only(self):  # S5.1: no file nodes, no subgraphs
        files = [f(f"a/{i:02}.py", a=2, d=1, comp="a") for i in range(11)]
        files += [f("a/new.py", old="a/old.py", comp="a"), f("b/x.bin", a=None, d=None, status="added")]
        out = tm.render(model(files, nodes={"a": "changed", "b": "added"}, edges={("a", "b"): "added"}))
        self.assertNotIn("subgraph", out)
        self.assertNotIn(".py", out)
        self.assertIn(f'  {tm.comp_id("a")}["a · 12 files +23 −11"]', out)
        self.assertIn(f'  {tm.comp_id("b")}["b · 1 file +0 −0"]', out)
        self.assertEqual(len(re.findall(r"^  \w+\[", out, re.M)), 2)

    def test_empty(self):
        out = tm.markdown(model([]))
        self.assertIn("No import edges between these components.", out)
        self.assertNotIn("```mermaid", out)
        self.assertIn('empty["no import edges"]', tm.render(model([])))
        self.assertIn("0 files +0 −0", out)

    def test_colors_and_edges(self):
        files = [f("a/x.py", status="added"), f("b/y.py", status="removed")]
        nodes = {"a": "added", "b": "removed", "c": "unchanged", "d": "changed"}
        edges = {("a", "c"): "added", ("b", "c"): "removed", ("d", "c"): "unchanged"}
        out = tm.render(model(files, nodes, edges))
        self.assertTrue(out.startswith("flowchart TD\n"))  # S7.1: layers top to bottom
        self.assertIn("classDef added fill:#d1fae5,stroke:#059669", out)
        a, b, c, d = map(tm.comp_id, "abcd")
        self.assertIn(f"  {a} --> {c}\n  {b} -.-> {c}\n  {d} --> {c}\n", out)
        self.assertIn("linkStyle 0 stroke:#059669", out)
        self.assertIn("linkStyle 1 stroke:#dc2626", out)
        self.assertNotIn("linkStyle 2", out)
        self.assertIn(f'  {c}["c"]', out)
        self.assertIn(f"class {a} added", out)
        self.assertIn(f"class {b} removed", out)
        self.assertIn(f"class {c} unchanged", out)

    def test_counts_and_isolated(self):  # S7.1
        files = [f("a/x.py", a=2, d=1), f("d/y.py"), f("e/z.md", a=3, d=2), f("t/q.py", a=0, d=4)]
        nodes = {"a": "changed", "c": "unchanged", "d": "changed", "e": "changed", "t": "changed"}
        m = model(files, nodes, {("a", "c"): "added", ("d", "c"): "changed", ("c", "a"): "unchanged",
                                 ("a", "d"): "removed"})
        m["diff"]["counts"] = {("a", "c"): (0, 3), ("d", "c"): (2, 3), ("c", "a"): (1, 1), ("a", "d"): (2, 0)}
        out = tm.render(m)
        a, c, d, e = map(tm.comp_id, "acde")
        self.assertIn(f'  {a} -->|"3"| {c}\n  {a} -.->|"2"| {d}\n  {c} -->|"1"| {a}\n'
                      f'  {d} -->|"2→3"| {c}\n', out)
        self.assertIn("  linkStyle 3 stroke:#d97706,stroke-width:2px", out)
        self.assertNotIn(e, out)
        self.assertEqual(len(tm.EDGE_RE.findall(out)), 4)
        md = tm.markdown(m)
        self.assertIn("```\n\nNot in diagram (no imports): e +3 −2 · t +0 −4\n", md)


class Table(unittest.TestCase):
    def test_table_rows(self):
        files = [f("b/z.py", a=3, d=2, comp="b_x"), f("a/n|ew.py", old="a/o*ld.py", comp="a"),
                 f("a/x.bin", a=None, d=None, comp="a")]
        sub = f("a/sub", a=0, d=0, comp="a")
        sub["submodule"] = ("1" * 40, "2" * 40)
        files.append(sub)
        out = tm.table(model(files))
        self.assertEqual(out.splitlines(), [
            "| component | file | +/− |", "|---|---|---|",
            "| b\\_x | `b/z.py` | +3 \u22122 |",
            "| a | `a/o*ld.py` \u2192 `a/n\\|ew.py` | +1 \u22120 |",
            "| a | `a/sub` | submodule 1111111\u21922222222 |",
            "| a | `a/x.bin` | binary |"])
        self.assertEqual(tm.table(model([])), "")
        self.assertEqual(tm.md_code("a`b``c"), "```a`b``c```")
        self.assertEqual(tm.md_code("`x\ny"), "`` `x y ``")

    def test_table_cap(self):
        files = [f(f"a/{i:03}.py", a=1, d=1) for i in range(60)]
        rows = tm.table(model(files)).splitlines()
        self.assertEqual(len(rows), 2 + 50 + 1)
        self.assertEqual(rows[-1], "| … | +10 more files | +10 −10 |")

    def test_table_cap_keeps_big_files(self):  # review #24: biggest first, then by path
        files = [f(f"a/t{i:02}.txt") for i in range(60)] + [f("z/core.py", a=900, d=1)]
        rows = tm.table(model(files)).splitlines()
        self.assertEqual(rows[2], "| z | `z/core.py` | +900 \u22121 |")
        self.assertEqual(rows[3], "| a | `a/t00.txt` | +1 \u22120 |")
        self.assertEqual(rows[-1], "| … | +11 more files | +11 \u22120 |")
        shown = [r for r in rows[2:-1]]
        self.assertEqual(len(shown), 50)
        self.assertEqual(len(set(shown)), 50)
        self.assertNotIn("a/t49.txt", "\n".join(shown))  # t49..t59 are only in the "more" row

    def test_markdown_with_table(self):
        out = tm.markdown(model([f("a/x.py")]), files=True)
        self.assertTrue(out.endswith("Not in diagram (no imports): a +1 −0\n\n"
                                     "| component | file | +/− |\n|---|---|---|\n| a | `a/x.py` | +1 −0 |\n"))
        self.assertNotIn("| component", tm.markdown(model([f("a/x.py")])))


def big_model(fan=9, comps=50):
    """Like the repo of review #2: many components x 10 files, many import edges."""
    names = [f"service_{c:03}_component_with_a_long_name" for c in range(comps)]
    files = [f(f"{n}/src/handlers/internal/module_{i}.py", a=3, comp=n, status="added")
             for n in names for i in range(10)]
    m = model(files, nodes={n: "added" for n in names})
    m["diff"]["edges"] = {(a, names[(k * 7 + j) % comps]): "added"
                          for k, a in enumerate(names) for j in range(1, fan)}
    for g in range(10):  # grey neighbors
        m["diff"]["nodes"][f"lib_{g}"] = "unchanged"
        m["diff"]["edges"][(names[g], f"lib_{g}")] = "unchanged"
    return m


class Budget(unittest.TestCase):  # review #2
    def test_fits_without_reduction(self):
        m = big_model()
        self.assertEqual(tm.fit(m), tm.render(m))
        self.assertEqual(m["reduced"], "")

    def test_steps_in_order(self):
        m = big_model()
        full, grey = len(tm.render(m)), len(tm.render(m, hide_grey=True))
        self.assertLess(grey, full)
        text = tm.fit(m, budget=grey)
        self.assertEqual(m["reduced"], f"reduced to fit {grey:,} chars, 499 edges: unchanged neighbors hidden")
        self.assertNotIn('"lib_0"', text)
        text = tm.fit(m, budget=2000)
        self.assertLessEqual(len(text), 2000)
        self.assertRegex(m["reduced"], r", only the \d+ biggest of 50 components$")
        out = tm.markdown(m, budget=2000)
        self.assertIn("· reduced to fit 2,000 chars, 499 edges: ", out.splitlines()[0])

    def test_edge_limit(self):  # Mermaid refuses 500 edges
        m = big_model(fan=23)
        text = tm.fit(m)
        self.assertLessEqual(len(text), tm.BUDGET)
        self.assertLessEqual(len(tm.EDGE_RE.findall(text)), tm.MAX_EDGES)
        self.assertIn("biggest of 50 components", m["reduced"])
        self.assertEqual(text.count("linkStyle"), 1)  # one line per edge status


NASTY = ["`x`.py", 'q"t.py', "#35;.py", "a&b;c.py", "<b>.py", "x|y.py", "%%c.py", "a:::b.py",
         "a-->b.py", "a]b).py", "{c}.py", "end", "a\\b.py", "é ✓.py", "*x*.py", "nl\nx.py",
         "'q'.py", "&amp;.py"]


def chrome():
    hits = glob.glob(os.path.expanduser("~/.cache/puppeteer/chrome-headless-shell/*/*/chrome-headless-shell"))
    return os.environ.get("PUPPETEER_EXECUTABLE_PATH") or (sorted(hits)[0] if hits else None)


@unittest.skipUnless(shutil.which("mmdc") and chrome(), "needs mmdc and headless Chrome")
class MermaidRenders(unittest.TestCase):
    def test_nasty_labels_render(self):  # review #4: one bad component name must not break the diagram
        files = [f(f"{n}/{n}", comp=n) for n in NASTY]
        with tempfile.TemporaryDirectory() as d:
            src, svg = os.path.join(d, "x.mmd"), os.path.join(d, "x.svg")
            with open(src, "w", encoding="utf-8") as fh:
                m = model(files, edges={(a, b): s for a, b, s in zip(
                    NASTY, NASTY[1:], ["added", "removed", "changed", "unchanged"] * 5)})
                m["diff"]["counts"] = {e: (1, 2) for e in m["diff"]["edges"]}
                fh.write(tm.render(m))
            p = subprocess.run(["mmdc", "-q", "-i", src, "-o", svg], capture_output=True, text=True,
                               env={**os.environ, "PUPPETEER_EXECUTABLE_PATH": chrome()})
            self.assertEqual(p.returncode, 0, p.stderr[-500:])
            self.assertNotIn("Syntax error", open(svg, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
