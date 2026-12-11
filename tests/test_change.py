"""Tests for change.py: the change model, ticket IDs, summary."""
import unittest
from unittest import mock

from _util import new_repo
import change
import to_mermaid


class Tickets(unittest.TestCase):
    def test_ticket_ids(self):
        got = change.ticket_ids("feat/S1.10-x", "T1.2.3 add\nfix S1.2 and S1.2, E2\nST1 x1.2 S1.2.3.4",
                                None)
        self.assertEqual(got, ["S1.2", "S1.2.3", "S1.10", "T1.2.3"])  # no dot, no ID: E2 is out

    def test_false_ticket_ids(self):  # review #14
        self.assertEqual(change.ticket_ids("S3 bucket fix on E2 with a T4 GPU, step S1"), [])
        known = {"E2", "S1.2"}
        self.assertEqual(change.ticket_ids("E2 and S1.2, S3 bucket, T9.9.9", known=known), ["E2", "S1.2"])

    def test_tickets_md_at_head_filters(self):
        r = new_repo(self)
        r.commit("init", {"tickets.md": "- E3 epic\n  - S2.1 story\n"})
        r.git("checkout", "-q", "-b", "feat/S2.1-pr")
        r.commit("S3 bucket fix for E3, see S9.9", {"b/x.py": ""})
        ch = change.collect("main...HEAD", cwd=str(r.path))
        self.assertEqual(ch["tickets"], ["E3", "S2.1"])

    def test_branch_and_messages(self):
        r = new_repo(self)
        r.commit("init", {"a.py": ""})
        r.git("checkout", "-q", "-b", "feat/S2.1-pr")
        r.commit("T1.1.1 add reader\n\nbody mentions E3", {"b/x.py": ""})
        ch = change.collect("main..HEAD", cwd=str(r.path))
        self.assertEqual(ch["tickets"], ["S2.1", "T1.1.1"])
        self.assertTrue(change.summary(ch)[0].endswith(" · Tickets: S2.1, T1.1.1"))
        ch = change.collect("main..HEAD", cwd=str(r.path), branch="other")
        self.assertEqual(ch["tickets"], ["T1.1.1"])
        r.git("checkout", "-q", "--detach")
        ch = change.collect("main..HEAD", cwd=str(r.path))
        self.assertEqual(ch["tickets"], ["T1.1.1"])

    def test_no_tickets(self):
        r = new_repo(self)
        r.commit("init", {"a.py": ""})
        r.commit("plain", {"a.py": "x\n"})
        ch = change.collect("HEAD~1..HEAD", cwd=str(r.path))
        self.assertNotIn("Tickets", change.summary(ch)[0])


class Model(unittest.TestCase):
    def test_file_status_and_rename_across_components(self):
        r = new_repo(self)
        r.commit("init", {"lib/mover.py": "a\nb\nc\nd\n", "lib/gone.py": "g\n", "lib/keep.py": "k\n"})
        r.commit("x", {"new/n.py": "n\n", "lib/keep.py": "k2\n"}, delete=["lib/gone.py"],
                 rename=[("lib/mover.py", "core/mover.py")])
        ch = change.collect("HEAD~1..HEAD", cwd=str(r.path))
        st = {f["path"]: f["status"] for f in ch["files"]}
        self.assertEqual(st, {"lib/gone.py": "removed", "lib/keep.py": "changed",
                              "new/n.py": "added", "core/mover.py": "changed"})
        self.assertEqual(ch["diff"]["nodes"], {"lib": "changed", "new": "added", "core": "added"})
        self.assertEqual(change.fmt_lines({"added": None}), "binary")

    def test_two_dot_uses_merge_base(self):  # review #13
        r = new_repo(self)
        r.commit("b", {"app/a.py": "a\n"})
        r.git("checkout", "-q", "-b", "feature")
        r.commit("f", {"app/b.py": "b\n"})
        r.git("checkout", "-q", "main")
        r.commit("t", {"auth/sso.py": "s\n"})
        for spec in ("main..feature", "main...feature"):
            ch = change.collect(spec, cwd=str(r.path))
            self.assertEqual([f["path"] for f in ch["files"]], ["app/b.py"], spec)
            self.assertEqual(ch["diff"]["nodes"], {"app": "changed"}, spec)


    def test_submodule_bump_is_changed(self):  # review #9
        r = new_repo(self)
        r.commit("init", {"app/a.py": "a\n"})
        old, new = r.git("rev-parse", "HEAD").strip(), "1" * 40
        r.git("update-index", "--add", "--cacheinfo", f"160000,{old},vendor/sub")
        r.commit("add sub")
        r.git("update-index", "--cacheinfo", f"160000,{new},vendor/sub")
        r.commit("bump sub")
        ch = change.collect("HEAD~1..HEAD", cwd=str(r.path))
        (f,) = ch["files"]
        self.assertEqual((f["status"], f["submodule"]), ("changed", (old, new)))
        self.assertEqual((f["added"], f["deleted"]), (0, 0))
        self.assertEqual(ch["diff"]["nodes"], {"vendor": "changed"})
        self.assertIn(f"| vendor | `vendor/sub` | submodule {old[:7]}→{new[:7]} |", to_mermaid.table(ch))
        self.assertIn("Not in diagram (no imports to or from other components): vendor +0 \u22120", to_mermaid.markdown(ch))
        ch = change.collect("HEAD~2..HEAD~1", cwd=str(r.path))
        self.assertEqual((ch["files"][0]["status"], ch["files"][0]["submodule"]), ("added", (None, old)))
        self.assertIn(f"| `vendor/sub` | submodule {old[:7]} |", to_mermaid.table(ch))


    def test_flow(self):  # S7.2: file edges at base and head, renames followed, tests left out
        r = new_repo(self)
        body = "".join(f"V{i} = {i}\n" for i in range(20))
        r.commit("init", {"a/old.py": "from b.lib import f\n" + body, "b/lib.py": "def f(): pass\ndef g(): pass\n",
                          "c/u.py": "import b.lib\n", "tests/t.py": "import b.lib\n"})
        r.commit("change", {"b/lib.py": "def f(): pass\ndef g(): pass\nX = 1\n", "a/new.py": "from b.lib import f, g\n" + body,
                            "tests/t.py": "import b.lib\nimport a.new\n"},
                 rename=[("a/old.py", "a/new.py")])
        ch = change.collect("HEAD~1..HEAD", cwd=str(r.path))
        self.assertEqual(ch["flow"]["edges"], {("a/new.py", "b/lib.py"): ("changed", ("f", "g")),
                                               ("c/u.py", "b/lib.py"): ("unchanged", ("b.lib",))})
        self.assertEqual(ch["flow"]["comp"], {"a/new.py": "a", "b/lib.py": "b", "c/u.py": "c"})

    def test_flow_doc(self):  # review #41: the first docstring line of each flow file, at head (base if removed)
        r = new_repo(self)
        r.commit("init", {"a/x.py": '"""Old x."""\nimport b.y\n', "b/y.py": '"""The y store."""\n',
                          "c/gone.py": '"""Gone soon."""\nimport b.y\n'})
        r.commit("change", {"a/x.py": '"""New x."""\nimport b.y\nb.y.f\n'}, delete=["c/gone.py"])
        ch = change.collect("HEAD~1..HEAD", cwd=str(r.path))
        self.assertEqual(ch["flow"]["doc"], {"a/x.py": "New x.", "b/y.py": "The y store.", "c/gone.py": "Gone soon."})

    def test_empty_change_skips_parse(self):  # review #19
        r = new_repo(self)
        r.commit("init", {"a/x.py": "import b.y\n", "b/y.py": ""})
        r.commit("empty")
        with mock.patch.object(change.graph, "build") as build, \
                mock.patch.object(change.gitio, "BlobReader") as blobs:
            ch = change.collect("HEAD~1..HEAD", cwd=str(r.path))
        build.assert_not_called()
        blobs.assert_not_called()
        self.assertEqual((ch["files"], ch["diff"]), ([], {"nodes": {}, "edges": {}, "counts": {}}))


if __name__ == "__main__":
    unittest.main()
