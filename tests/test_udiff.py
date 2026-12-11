"""Tests for udiff.py: the unified diff parser."""
import unittest

from _util import new_repo
import gitio
import udiff

TEXT = """diff --git a/a.py b/a.py
index 1..2 100644
--- a/a.py
+++ b/a.py
@@ -1,3 +1,3 @@ def f():
 x
--- not a header
+++ not a header
 y
@@ -9 +9,2 @@
-z
\\ No newline at end of file
+z
+w
diff --git "a/q\\"t\\303\\251.py" "b/q\\"t\\303\\251.py"
new file mode 100644
--- /dev/null
+++ "b/q\\"t\\303\\251.py"
@@ -0,0 +1 @@
+n
diff --git a/old name.txt b/new name.txt
similarity index 90%
rename from old name.txt
rename to new name.txt
diff --git a/img.png b/img.png
deleted file mode 100644
Binary files a/img.png and /dev/null differ
diff --git a/x y b/x y
old mode 100644
new mode 100755
"""


class Parse(unittest.TestCase):
    def test_parse(self):
        a, q, ren, img, mode = udiff.parse(TEXT)
        self.assertEqual((a["old"], a["new"]), ("a.py", "a.py"))
        self.assertEqual(len(a["hunks"]), 2)
        h1, h2 = a["hunks"]
        self.assertEqual((h1["old"], h1["new"], h1["section"]), (1, 1, "def f():"))
        self.assertEqual(h1["lines"], [(" ", "x"), ("-", "-- not a header"), ("+", "++ not a header"),
                                       (" ", "y")])
        self.assertEqual(h2["lines"], [("-", "z"), ("\\", " No newline at end of file"),
                                       ("+", "z"), ("+", "w")])
        self.assertEqual(udiff.size(a), 8)
        self.assertEqual((q["old"], q["new"]), (None, 'q"té.py'))
        self.assertEqual(udiff.key(q), ('q"té.py', 'q"té.py'))
        self.assertEqual(udiff.key(ren), ("old name.txt", "new name.txt"))
        self.assertEqual(ren["hunks"], [])
        self.assertTrue(img["binary"])
        self.assertEqual(udiff.key(img), ("img.png", "img.png"))
        self.assertEqual((mode["old"], mode["new"]), ("x y", "x y"))
        self.assertEqual(mode["meta"], ["old mode 100644", "new mode 100755"])
        self.assertEqual(udiff.parse("junk\n"), [])

    def test_unquote(self):
        self.assertEqual(udiff.unquote('"a\\tb\\\\c\\"d"'), 'a\tb\\c"d')
        self.assertEqual(udiff.unquote("plain"), "plain")
        self.assertEqual(udiff.unquote('"\\q\\é"'), "q\\é")

    def test_git_line_paths(self):
        self.assertEqual(udiff.git_line_paths('a/x "b/y z"'), ("x", "y z"))
        self.assertEqual(udiff.git_line_paths('"a/y z" b/x'), ("y z", "x"))
        self.assertEqual(udiff.git_line_paths("a/p q b/r s"), ("p q", "r s"))

    def test_real_git(self):  # the parser and gitio.patch agree with numstat on real output
        r = new_repo(self)
        r.commit("init", {"m.py": "1\n2\n3\n", "tab\tname.py": "t\n", "gone.txt": "g\n",
                          "mv/a.txt": "a\nb\nc\nd\ne\n"})
        r.commit("x", {"m.py": "1\nTWO\n3\n", "tab\tname.py": "t2\n", "bin.dat": b"\x00\x01"},
                 delete=["gone.txt"], rename=[("mv/a.txt", "mv/b.txt")])
        r.git("config", "diff.noprefix", "true")  # user config must not change the format
        r.git("config", "diff.mnemonicPrefix", "true")
        files = udiff.parse(gitio.patch("HEAD~1", "HEAD", cwd=str(r.path)))
        keys = sorted(udiff.key(f) for f in files)
        want = sorted((f["old"], f["path"]) for f in gitio.numstat("HEAD~1", "HEAD", cwd=str(r.path)))
        self.assertEqual(keys, want)
        m = next(f for f in files if f["new"] == "m.py")
        self.assertEqual(m["hunks"][0]["lines"], [(" ", "1"), ("-", "2"), ("+", "TWO"), (" ", "3")])

    def test_spaces_in_paths(self):  # review #20: git adds a tab after a path with a space
        r = new_repo(self)
        r.commit("b", {"my file.txt": "a\n", "sp old.txt": "".join(f"{i}\n" for i in range(40)),
                       "gone file.txt": "g\n", "q\tsp ace.txt": "q\n"})
        r.commit("h", {"my file.txt": "b\n", "new file.txt": "n\n", "q\tsp ace.txt": "Q\n"},
                 delete=["gone file.txt"], rename=[("sp old.txt", "sp new.txt")])
        files = udiff.parse(gitio.patch("HEAD~1", "HEAD", cwd=str(r.path)))
        self.assertEqual(sorted(udiff.key(f) for f in files),
                         sorted((f["old"], f["path"]) for f in gitio.numstat("HEAD~1", "HEAD", cwd=str(r.path))))
        self.assertEqual(sorted(udiff.key(f) for f in files),
                         [("gone file.txt", "gone file.txt"), ("my file.txt", "my file.txt"),
                          ("new file.txt", "new file.txt"), ("q\tsp ace.txt", "q\tsp ace.txt"),
                          ("sp old.txt", "sp new.txt")])

    def test_header_tab_and_copy(self):
        a, c = udiff.parse('diff --git "a/x y\\tz" "b/x y\\tz"\n--- "a/x y\\tz"\t\n+++ "b/x y\\tz"\t\n'
                           "diff --git a/s b/t u\nsimilarity index 90%\ncopy from s\ncopy to t u\n")
        self.assertEqual(udiff.key(a), ("x y\tz", "x y\tz"))
        self.assertEqual(udiff.key(c), ("s", "t u"))


if __name__ == "__main__":
    unittest.main()
