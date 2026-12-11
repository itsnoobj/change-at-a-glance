"""Tests for change.py: the change model, ticket IDs, summary."""
import unittest

from _util import new_repo
import change


class Tickets(unittest.TestCase):
    def test_ticket_ids(self):
        got = change.ticket_ids("feat/S1.10-x", "T1.2.3 add\nfix S1.2 and S1.2, E2\nST1 x1.2 S1.2.3.4",
                                None)
        self.assertEqual(got, ["E2", "S1.2", "S1.2.3", "S1.10", "T1.2.3"])

    def test_branch_and_messages(self):
        r = new_repo(self)
        r.commit("init", {"a.py": ""})
        r.git("checkout", "-q", "-b", "feat/S2.1-pr")
        r.commit("T1.1.1 add reader\n\nbody mentions E3", {"b/x.py": ""})
        ch = change.collect("main..HEAD", cwd=str(r.path))
        self.assertEqual(ch["tickets"], ["E3", "S2.1", "T1.1.1"])
        self.assertTrue(change.summary(ch)[0].endswith(" · Tickets: E3, S2.1, T1.1.1"))
        ch = change.collect("main..HEAD", cwd=str(r.path), branch="other")
        self.assertEqual(ch["tickets"], ["E3", "T1.1.1"])
        r.git("checkout", "-q", "--detach")
        ch = change.collect("main..HEAD", cwd=str(r.path))
        self.assertEqual(ch["tickets"], ["E3", "T1.1.1"])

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


if __name__ == "__main__":
    unittest.main()
