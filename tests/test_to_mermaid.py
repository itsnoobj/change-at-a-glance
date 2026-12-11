"""Tests for to_mermaid.py."""
import unittest

import to_mermaid as tm


def f(path, a=1, d=0, old=None, comp=None):
    return {"path": path, "old": old or path, "added": a, "deleted": d,
            "component": comp or path.split("/")[0]}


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
        ch = {"range": "x..y", "files": files, "components": {"a": files}}
        out = tm.render(ch)
        self.assertEqual(out.count("    f_"), 8)
        self.assertIn('c_a_more["… +4 more files"]', out)
        files2 = [files[-1]]
        out2 = tm.render({"range": "x..y", "files": files2, "components": {"a": files2}})
        self.assertIn("a/old.py → a/new.py +1 −0", out2)

    def test_empty(self):
        out = tm.markdown({"range": "x..y", "files": [], "components": {}})
        self.assertIn('empty["no changes"]', out)


if __name__ == "__main__":
    unittest.main()
