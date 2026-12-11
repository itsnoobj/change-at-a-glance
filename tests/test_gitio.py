"""Tests for gitio.py."""
import unittest

from _util import new_repo
import gitio


class Parse(unittest.TestCase):
    def test_parse_range(self):
        self.assertEqual(gitio.parse_range("a..b"), ("a", "b", False))
        self.assertEqual(gitio.parse_range("origin/main...HEAD"), ("origin/main", "HEAD", True))
        self.assertEqual(gitio.parse_range("HEAD~3..HEAD"), ("HEAD~3", "HEAD", False))
        # review #18: an empty side is HEAD, like git
        self.assertEqual(gitio.parse_range("HEAD.."), ("HEAD", "HEAD", False))
        self.assertEqual(gitio.parse_range("main.."), ("main", "HEAD", False))
        self.assertEqual(gitio.parse_range("..b"), ("HEAD", "b", False))
        self.assertEqual(gitio.parse_range("main..."), ("main", "HEAD", True))
        for bad in ("", "main", "a....b", "a.b"):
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

    def test_user_config_does_not_change_numstat(self):  # review #23
        for k, v in (("diff.relative", "true"), ("diff.noprefix", "true"), ("color.ui", "always"),
                     ("diff.external", "false")):
            self.r.git("config", k, v)
        sub = str(self.r.path / "a")
        files = gitio.numstat("main", "feat", True, sub)
        self.assertEqual([(f["path"], f["added"], f["deleted"]) for f in files],
                         [("a/x.py", 2, 1), ("b/y.py", 1, 0)])
        self.assertIn("diff --git a/b/y.py b/b/y.py", gitio.patch("main", "feat", sub))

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

    def test_default_range_master_and_origin_head(self):  # review #18
        r = new_repo(self, branch="master")
        r.commit("1", {"a": "a\n"})
        cwd = str(r.path)
        self.assertEqual(gitio.default_range(cwd), "master...HEAD")
        r.git("update-ref", "refs/remotes/origin/trunk", "master")
        r.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.assertEqual(gitio.default_range(cwd), "origin/HEAD...HEAD")
        r2 = new_repo(self, branch="dev")
        r2.commit("1", {"a": "a\n"})
        with self.assertRaisesRegex(gitio.GitError, "no default base"):
            gitio.default_range(str(r2.path))

    def test_tree_and_blobs(self):
        tree = gitio.ls_tree("feat", self.cwd)
        self.assertEqual(sorted(tree), ["README", "a/x.py", "b/y.py"])
        with gitio.BlobReader(self.cwd) as r:
            self.assertEqual(r.read(tree["a/x.py"]), b"1\n3\n4\n")
            self.assertEqual(r.read(tree["README"]), b"r\n")
            self.assertIsNone(r.read("0" * 40))
            self.assertEqual(r.read(tree["b/y.py"]), b"y\n")
