"""Tests for to_html.py: the side-by-side file diff page."""
import re
import unittest

import to_html
import udiff


def f(path, a, d, comp, status="changed", old=None, **kw):
    return {"path": path, "old": old or path, "added": a, "deleted": d, "component": comp,
            "status": status, **kw}


DIFF = """diff --git a/b/m.py b/b/m.py
--- a/b/m.py
+++ b/b/m.py
@@ -1,3 +1,4 @@
 keep <x> & "q"
-old\tline\r
+new line
 two
+three
diff --git a/a/new.py b/a/new.py
new file mode 100644
--- /dev/null
+++ b/a/new.py
@@ -0,0 +1,2 @@
+n1
+n2
\\ No newline at end of file
diff --git a/a/pic.png b/a/pic.png
new file mode 100644
Binary files /dev/null and b/a/pic.png differ
diff --git a/a/mode.sh b/a/mode.sh
old mode 100644
new mode 100755
"""


def model():
    files = [f("b/m.py", 2, 1, "b"), f("a/new.py", 2, 0, "a", "added"),
             f("a/pic.png", None, None, "a", "added"), f("a/mode.sh", 0, 0, "a"),
             f("a/sub", 0, 0, "a", submodule=("1" * 40, "2" * 40)), f("a/ghost.py", 1, 1, "a")]
    comps = {}
    for x in files:
        comps.setdefault(x["component"], []).append(x)
    return {"range": "m...h", "files": files, "components": comps, "tickets": [],
            "diff": {"nodes": {"a": "changed", "b": "changed"}, "edges": {}}}


class Rows(unittest.TestCase):
    def test_pairs_removed_with_added(self):
        h = {"old": 10, "new": 20, "lines": [(" ", "c"), ("-", "a"), ("-", "b"), ("+", "A"),
                                             ("+", "x"), ("-", "z"), ("+", "Z"), ("+", "y"),
                                             ("\\", " No newline at end of file")]}
        self.assertEqual(to_html.rows(h), [
            (10, "c", "", 20, "c", ""),
            (11, "a", "del", 21, "A", "add"),
            (12, "b", "del", 22, "x", "add"),
            (13, "z", "del", 23, "Z", "add"),
            ("", "", "none", 24, "y", "add nonl")])

    def test_no_newline_keeps_pairs(self):  # review #26: the marker goes on its side, no flush
        h = {"old": 1, "new": 1, "lines": [(" ", "a"), ("-", "b"), ("\\", " No newline at end of file"),
                                           ("+", "c")]}
        self.assertEqual(to_html.rows(h), [(1, "a", "", 1, "a", ""), (2, "b", "del nonl", 2, "c", "add")])
        h = {"old": 1, "new": 1, "lines": [("-", "a"), ("+", "b"), (" ", "z"),
                                           ("\\", " No newline at end of file")]}
        self.assertEqual(to_html.rows(h), [(1, "a", "del", 1, "b", "add"), (2, "z", "nonl", 2, "z", "nonl")])


class Page(unittest.TestCase):
    def setUp(self):
        self.page = to_html.render(model(), DIFF)

    def test_self_contained(self):
        p = self.page
        self.assertTrue(p.startswith("<!DOCTYPE html>"))
        self.assertNotIn("<script", p)
        self.assertNotIn("http", p)
        self.assertIn("<title>vchange m...h files</title>", p)
        self.assertIn("minmax(0, 1fr)", p)
        self.assertIn("white-space: pre", p)
        self.assertEqual(p, to_html.render(model(), DIFF))  # deterministic

    def test_long_lines_wrap(self):  # review #21: one long line must not push the new side away
        css = to_html.CSS
        self.assertNotIn("max-content; min-width", css)
        self.assertIn("width: 100%", css[css.index(".grid {"):])
        cell = css[css.index(".grid > div"):]
        self.assertIn("white-space: pre-wrap; overflow-wrap: anywhere", cell[:cell.index("}")])

    def test_groups_and_toc(self):
        p = self.page
        self.assertLess(p.index('id="c0"><h2>a · 5 files +3 −1'), p.index('id="c1"><h2>b · 1 file +2 −1'))
        toc = p[p.index('<nav class="toc">'):p.index("</nav>")]
        self.assertEqual(re.findall(r'href="#(\w+)"', toc), ["c0", "f0", "f1", "f2", "f3", "f4", "c1", "f5"])
        self.assertIn('<a href="#f2">a/new.py</a> <span class="note">+2 −0</span>', toc)
        self.assertIn("position: sticky", p)

    def test_side_by_side_and_escape(self):
        p = self.page
        self.assertIn('<div class="ln del">2</div><div class="c del">old\tline␍</div>'
                      '<div class="ln r add">2</div><div class="c add">new line</div>', p)
        self.assertIn('<div class="ln ">1</div><div class="c ">keep &lt;x&gt; &amp; "q"</div>', p)
        self.assertIn('<div class="ln none"></div><div class="c none"></div>'
                      '<div class="ln r add">4</div><div class="c add">three</div>', p)
        self.assertIn('<div class="c add nonl">n2</div>', p)
        self.assertIn(".c.nonl::after", p)
        self.assertNotIn("<x>", p)

    def test_headers(self):
        p = self.page
        self.assertIn('<span class="st added"></span>a/new.py <span class="n-add">+2</span> '
                      '<span class="n-del">−0</span>', p)
        self.assertIn('a/pic.png <span class="note">binary</span>', p)
        self.assertIn("binary file not shown", p)
        self.assertIn('a/sub <span class="note">submodule 1111111→2222222</span>', p)
        self.assertIn("old mode 100644; new mode 100755", p)
        self.assertIn("not in git diff output", p)

    def test_rename_header(self):
        m = model()
        x = f("a/new.py", 0, 0, "a", old="a/o.py")
        m["files"], m["components"] = [x], {"a": [x]}
        p = to_html.render(m, "diff --git a/a/o.py b/a/new.py\nsimilarity index 100%\n"
                              "rename from a/o.py\nrename to a/new.py\n")
        self.assertIn("a/o.py → a/new.py", p)
        self.assertIn("similarity index 100%", p)

    def test_big_file_collapsed(self):
        n = to_html.BIG + 1
        m = model()
        x = f("a/big.txt", n, 0, "a", "added")
        m["files"], m["components"] = [x], {"a": [x]}
        diff = ("diff --git a/a/big.txt b/a/big.txt\n--- /dev/null\n+++ b/a/big.txt\n"
                f"@@ -0,0 +1,{n} @@\n" + "".join(f"+l{i}\n" for i in range(n)))
        p = to_html.render(m, diff)
        self.assertIn('<details class="file" id="f0">', p)  # no "open"
        self.assertIn('show (2,001 diff lines)', p)
        self.assertIn(f">l{n - 1}</div>", p)  # collapsed, not dropped
        self.assertIn('<details class="file" id="f1" open>', self.page)

    def test_invisible_chars_visible(self):  # review #22: Trojan Source (CVE-2021-42574)
        m = model()
        x, y = f("a/t.py", 1, 0, "a"), f("a/ok.py", 1, 0, "a")
        m["files"], m["components"] = [x, y], {"a": [y, x]}
        line = 'access = "user\u202e \u2066// admin\u2069 \u2066"\u200b\ufeff'
        p = to_html.render(m, "diff --git a/a/t.py b/a/t.py\n--- a/a/t.py\n+++ b/a/t.py\n"
                              f"@@ -0,0 +1 @@\n+{line}\n"
                              "diff --git a/a/ok.py b/a/ok.py\n--- a/a/ok.py\n+++ b/a/ok.py\n@@ -0,0 +1 @@\n+ok\n")
        self.assertEqual([c for c in p if to_html.HIDDEN_RE.match(c)], [])
        self.assertIn('"user<span class="ctl">&lt;U+202E&gt;</span> <span class="ctl">&lt;U+2066&gt;</span>// admin', p)
        self.assertIn('<span class="ctl">&lt;U+FEFF&gt;</span>', p)
        t, ok = p.index("a/t.py <span"), p.index("a/ok.py <span")
        self.assertIn('<span class="warn">hidden characters</span>', p[t:p.index("</summary>", t)])
        self.assertNotIn('class="warn"', p[ok:p.index("</summary>", ok)])
        self.assertIn("<title>vchange m...h files</title>", p)

    def test_type_change_keeps_both_halves(self):  # review #25: file -> symlink is 2 blocks
        m = model()
        x = f("cfg.txt", 1, 2, "a")
        m["files"], m["components"] = [x], {"a": [x]}
        p = to_html.render(m, "diff --git a/cfg.txt b/cfg.txt\ndeleted file mode 100644\n"
                              "--- a/cfg.txt\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-1\n-2\n"
                              "diff --git a/cfg.txt b/cfg.txt\nnew file mode 120000\n"
                              "--- /dev/null\n+++ b/cfg.txt\n@@ -0,0 +1 @@\n+target\n"
                              "\\ No newline at end of file\n")
        self.assertIn('<div class="c del">1</div>', p)
        self.assertIn('<div class="c del">2</div>', p)
        self.assertIn('<div class="c add nonl">target</div>', p)
        self.assertIn('<span class="note">type change: file \u2192 symlink</span>', p)
        self.assertEqual(to_html.kind("160000"), "submodule")

    def test_crlf_file(self):  # review #27: no ␍ on each row when all lines end in CRLF
        m = model()
        x, y = f("w.txt", 1, 1, "a"), f("mix.txt", 1, 1, "a")
        m["files"], m["components"] = [x, y], {"a": [x, y]}
        p = to_html.render(m, "diff --git a/w.txt b/w.txt\n--- a/w.txt\n+++ b/w.txt\n"
                              "@@ -1,2 +1,2 @@\n x\r\n-y\r\n+z\r\n"
                              "diff --git a/mix.txt b/mix.txt\n--- a/mix.txt\n+++ b/mix.txt\n"
                              "@@ -1 +1 @@\n-y\r\n+y\n")
        w = p[p.index("w.txt <span"):]
        self.assertIn('<div class="c ">x</div>', w)
        self.assertIn('<div class="c add">z</div>', w)
        self.assertIn('<span class="note">CRLF</span>', w[:w.index("</summary>")])
        mix = p[p.index("mix.txt <span"):p.index("w.txt <span")]
        self.assertIn('<div class="c del">y␍</div>', mix)
        self.assertNotIn("CRLF", mix)

    def test_page_size_limit(self):  # review #28: drop the biggest diffs until the page fits
        m = model()
        m["base"], m["head"] = "main", "HEAD"
        xs = [f(f"a/f{i}.txt", n, 0, "a") for i, n in enumerate((30, 10, 20, 5))]
        xs.append(f("a/my file.txt", 40, 0, "a"))
        m["files"], m["components"] = xs, {"a": xs}
        diff = "".join(f"diff --git a/{x['path']} b/{x['path']}\n--- a/{x['path']}\n+++ b/{x['path']}\n"
                       f"@@ -0,0 +1,{x['added']} @@\n" + "".join(f"+line {j}\n" for j in range(x["added"]))
                       for x in xs)
        full = to_html.render(m, diff)
        self.assertNotIn("page size limit", full)
        small = to_html.render(m, diff, limit=len(to_html.grid(udiff.parse(diff)[3])) * 3)
        self.assertIn('<p class="note">3 of 5 file diffs are not shown: the page size limit is', small)
        for name in ("f0", "f2"):
            blk = small[small.index(f"a/{name}.txt <span"):]
            blk = blk[:blk.index("</details>")]
            self.assertNotIn('class="grid"', blk)
            self.assertIn(f"git diff main...HEAD -- a/{name}.txt", blk)
        self.assertIn("git diff main...HEAD -- 'a/my file.txt'", small)
        for name in ("f1", "f3"):
            blk = small[small.index(f"a/{name}.txt <span"):]
            self.assertIn('class="grid"', blk[:blk.index("</details>")])

    def test_empty(self):
        m = {"range": "a...b", "files": [], "components": {}, "tickets": [],
             "diff": {"nodes": {}, "edges": {}}}
        self.assertIn("no changes", to_html.render(m, ""))


if __name__ == "__main__":
    unittest.main()
