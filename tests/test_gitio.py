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

    def test_split_rename(self):
        self.assertEqual(gitio.split_rename("a.py"), ("a.py", "a.py"))
        self.assertEqual(gitio.split_rename("a.py => b.py"), ("a.py", "b.py"))
        self.assertEqual(gitio.split_rename("src/{a => b}/x.py"), ("src/a/x.py", "src/b/x.py"))
        self.assertEqual(gitio.split_rename("src/{ => sub}/x.py"), ("src/x.py", "src/sub/x.py"))
        self.assertEqual(gitio.split_rename("{old => new}/x.py"), ("old/x.py", "new/x.py"))

    def test_parse_numstat(self):
        text = "1\t2\tb.py\n-\t-\timg.png\n3\t0\tsrc/{a => b}/x.py\nnoise\n0\t0\t\"q\\\"t.py\"\n"
        got = gitio.parse_numstat(text)
        self.assertEqual([f["path"] for f in got], ['b.py', 'img.png', 'q"t.py', "src/b/x.py"])
        self.assertEqual(got[1]["added"], None)
        self.assertEqual(got[3]["old"], "src/a/x.py")
        self.assertEqual((got[0]["added"], got[0]["deleted"]), (1, 2))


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
