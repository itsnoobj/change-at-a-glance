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

    def test_ids(self):
        for name in ("api", "(root)", "a-b", "a_b", "pay", "pay_more"):
            self.assertRegex(tm.comp_id(name), r"^c_[0-9a-f]{10}$")
            self.assertRegex(tm.more_id(name), r"^m_[0-9a-f]{10}$")
        self.assertNotEqual(tm.comp_id("a-b"), tm.comp_id("a_b"))
        self.assertRegex(tm.file_id("a/b.py"), r"^f_[0-9a-f]{10}$")

    def test_no_id_clash(self):  # review #5: component pay_more vs "more" node of pay
        files = [f(f"pay/{c}.py", comp="pay") for c in "abcdefghi"] + [f("pay_more/q.py")]
        out = tm.render(model(files))
        ids = re.findall(r"^\s*(?:subgraph )?(\w+)\[", out, re.M)
        self.assertEqual(len(ids), len(set(ids)), ids)
        self.assertIn("more files", out)

    def test_cap_and_rename(self):
        files = [f(f"a/{i:02}.py", comp="a") for i in range(11)]
        files.append(f("a/new.py", old="a/old.py", comp="a"))
        out = tm.render(model(files))
        self.assertEqual(out.count("    f_"), 8)
        self.assertIn(tm.more_id("a") + "[\"… +4 more files\u00a0+4\u00a0\u22120\"]", out)
        files2 = [files[-1]]
        out2 = tm.render(model(files2))
        self.assertIn("a/old.py \u2192 a/new.py\u00a0+1\u00a0\u22120", out2)

    def test_cap_keeps_biggest_files(self):  # review #12
        files = [f(f"pay/{c}_init.py", a=1, comp="pay", status="added") for c in "abcdefgh"]
        files += [f("pay/zz_ledger.py", a=900, comp="pay", status="added"),
                  f("pay/bin.png", a=None, d=None, comp="pay", status="added")]
        out = tm.render(model(files))
        self.assertIn("pay/zz_ledger.py", out)
        shown = re.findall(r'"(pay/[^"\u00a0]+)', out)
        self.assertEqual(shown, ["pay/zz_ledger.py"] + [f"pay/{c}_init.py" for c in "abcdefg"])
        self.assertIn(tm.more_id("pay") + '["… +2 more files\u00a0+1\u00a0\u22120"]', out)
        self.assertRegex(out, rf"class [^ ]*{tm.more_id('pay')}[^ ]* added")
        files[0]["status"] = "changed"  # mixed hidden statuses -> changed
        files[1]["status"] = "removed"
        files[0]["added"] = files[1]["added"] = 0
        out = tm.render(model(files))
        self.assertRegex(out, rf"class [^ ]*{tm.more_id('pay')}[^ ]* changed")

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
        a, b, c, d = map(tm.comp_id, "abcd")
        self.assertIn(f"  {a} --> {c}\n  {b} -.-> {c}\n  {d} --> {c}\n", out)
        self.assertIn("linkStyle 0 stroke:#059669", out)
        self.assertIn("linkStyle 1 stroke:#dc2626", out)
        self.assertNotIn("linkStyle 2", out)
        self.assertIn(f'  {c}["c"]', out)
        self.assertIn(f"class {a},{tm.file_id('a/x.py')} added", out)
        self.assertIn(f"class {c} unchanged", out)


NASTY = ["`x`.py", 'q"t.py', "#35;.py", "a&b;c.py", "<b>.py", "x|y.py", "%%c.py", "a:::b.py",
         "a-->b.py", "a]b).py", "{c}.py", "end", "a\\b.py", "é ✓.py", "*x*.py", "nl\nx.py",
         "'q'.py", "&amp;.py"]


def chrome():
    hits = glob.glob(os.path.expanduser("~/.cache/puppeteer/chrome-headless-shell/*/*/chrome-headless-shell"))
    return os.environ.get("PUPPETEER_EXECUTABLE_PATH") or (sorted(hits)[0] if hits else None)


@unittest.skipUnless(shutil.which("mmdc") and chrome(), "needs mmdc and headless Chrome")
class MermaidRenders(unittest.TestCase):
    def test_nasty_labels_render(self):  # review #4: one bad file name must not break the diagram
        files = [f(f"{n}/{n}", comp=n) for n in NASTY]
        with tempfile.TemporaryDirectory() as d:
            src, svg = os.path.join(d, "x.mmd"), os.path.join(d, "x.svg")
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(tm.render(model(files)))
            p = subprocess.run(["mmdc", "-q", "-i", src, "-o", svg], capture_output=True, text=True,
                               env={**os.environ, "PUPPETEER_EXECUTABLE_PATH": chrome()})
            self.assertEqual(p.returncode, 0, p.stderr[-500:])
            self.assertNotIn("Syntax error", open(svg, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
