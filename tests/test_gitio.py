"""Tests for gitio.py."""
import unittest

from _util import new_repo
import gitio


class Parse(unittest.TestCase):
    def test_parse_range(self):
        self.assertEqual(gitio.parse_range("a..b"), ("a", "b", False))
        self.assertEqual(gitio.parse_range("origin/main...HEAD"), ("origin/main", "HEAD", True))
        self.assertEqual(gitio.parse_range("HEAD~3..HEAD"), ("HEAD~3", "HEAD", False))
        for bad in ("", "main", "a....b", "..b", "a.."):
            with self.assertRaises(ValueError, msg=bad):
                gitio.parse_range(bad)

    def test_parse_numstat_z(self):
        text = ("1\t2\tb.py\0-\t-\timg.png\0" "3\t0\t\0src/a/x.py\0src/b/x.py\0"
                "0\t0\tq\"t\tab.py\0" "4\t1\tarrow => name.txt\0")
        got = gitio.parse_numstat(text)
        self.assertEqual([f["path"] for f in got],
                         ["arrow => name.txt", "b.py", "img.png", 'q"t\tab.py', "src/b/x.py"])
        self.assertEqual(got[2]["added"], None)
        self.assertEqual(got[4]["old"], "src/a/x.py")
        self.assertEqual(got[0]["old"], "arrow => name.txt")
        self.assertEqual((got[1]["added"], got[1]["deleted"]), (1, 2))


class WithRepo(unittest.TestCase):
    def setUp(self):
        self.r = new_repo(self)
        self.r.commit("one", {"a/x.py": "1\n2\n", "README": "r\n"})
        self.r.git("checkout", "-q", "-b", "feat")
        self.r.commit("two", {"a/x.py": "1\n3\n4\n", "b/y.py": "y\n"})
        self.cwd = str(self.r.path)

    def test_numstat_and_base(self):
        files = gitio.numstat("main", "feat", True, self.cwd)
        self.assertEqual([(f["path"], f["added"], f["deleted"]) for f in files],
                         [("a/x.py", 2, 1), ("b/y.py", 1, 0)])
        mb = gitio.base_commit("main", "feat", True, self.cwd)
        self.assertEqual(mb, self.r.git("rev-parse", "main").strip())
        self.assertEqual(gitio.base_commit("feat~1", "feat", False, self.cwd), mb)

    def test_odd_names_and_renames(self):  # review #16
        self.r.commit("odd", {"arrow => name.txt": "d\n", "tab\there.py": "t\n", "é.py": "e\n"},
                      rename=[("b/y.py", "c/{y}.py")])
        files = gitio.numstat("feat~1", "feat", True, self.cwd)
        got = sorted((f["old"], f["path"]) for f in files)
        self.assertEqual(got, [("arrow => name.txt", "arrow => name.txt"), ("b/y.py", "c/{y}.py"),
                               ("tab\there.py", "tab\there.py"), ("é.py", "é.py")])

    def test_unknown_rev(self):
        with self.assertRaises(gitio.GitError):
            gitio.base_commit("nope", "feat", True, self.cwd)
        with self.assertRaises(gitio.GitError):
            gitio.git(["rev-parse", "nope"], self.cwd)

    def test_default_range(self):
        self.assertEqual(gitio.default_range(self.cwd), "main...HEAD")
        self.r.git("update-ref", "refs/remotes/origin/main", "main")
        self.assertEqual(gitio.default_range(self.cwd), "origin/main...HEAD")
        self.assertEqual(gitio.toplevel(self.cwd), self.cwd)

    def test_tree_and_blobs(self):
        tree = gitio.ls_tree("feat", self.cwd)
        self.assertEqual(sorted(tree), ["README", "a/x.py", "b/y.py"])
        with gitio.BlobReader(self.cwd) as r:
            self.assertEqual(r.read(tree["a/x.py"]), b"1\n3\n4\n")
            self.assertEqual(r.read(tree["README"]), b"r\n")
            self.assertIsNone(r.read("0" * 40))
            self.assertEqual(r.read(tree["b/y.py"]), b"y\n")
