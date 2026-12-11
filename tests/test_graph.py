"""Tests for graph.py: components, import resolution, graph build."""
import unittest

import graph


def build(files):
    """files: {path: source text} -> graph."""
    tree = {p: p for p in files}
    return graph.build(tree, lambda p, sha: graph.raw_imports(p, files[p].encode()))


class Components(unittest.TestCase):
    def test_default(self):
        self.assertEqual(graph.component("a/b/c.py"), "a")
        self.assertEqual(graph.component("setup.py"), "(root)")


class ArchMap(unittest.TestCase):
    def test_glob(self):
        m = lambda pat, path: bool(graph.glob_re(pat).fullmatch(path))
        self.assertTrue(m("src/api/**", "src/api/v1/x.py"))
        self.assertTrue(m("src/**/x.py", "src/x.py"))
        self.assertTrue(m("src/**/x.py", "src/a/b/x.py"))
        self.assertFalse(m("src/*.py", "src/a/x.py"))
        self.assertTrue(m("src/?.py", "src/a.py"))
        self.assertTrue(m("src/[ab].py", "src/b.py"))
        self.assertTrue(m("src/[!ab].py", "src/c.py"))
        self.assertFalse(m("src/[!ab].py", "src/a.py"))
        self.assertTrue(m("docs/", "docs/a/b.md"))
        self.assertTrue(m("lib", "lib/x.js"))
        self.assertTrue(m("lib", "lib"))
        self.assertFalse(m("lib", "library/x.js"))
        self.assertTrue(m("a+b/*.py", "a+b/x.py"))

    def test_parse_and_first_match(self):
        rules = graph.parse_archmap("# comment\n\napi: src/api/**, svc/*.py  # trailing\n"
                                    "core: src/**\n")
        comp = graph.mapper(rules)
        self.assertEqual(comp("src/api/x.py"), "api")
        self.assertEqual(comp("svc/y.py"), "api")
        self.assertEqual(comp("src/db/x.py"), "core")
        self.assertEqual(comp("tests/t.py"), "tests")
        with self.assertRaises(ValueError):
            graph.parse_archmap("ok: a\nbroken line\n")


class Model(unittest.TestCase):  # S9.1: the C4 model lines in arch.map
    TEXT = ("system vchange | vchange\n"
            "person dev | Developer / coding agent | Person\n"
            "external repo | Git repository | External | db   # a cylinder\n"
            "external gh | GitHub / GitLab | External: gh, glab\n"
            "component cli | CLI \u00b7 vchange | Component: Python | skill/scripts/vchange | Parses commands\n"
            "old: skill/scripts/old.py\n"
            "component model | Change model | Component | skill/**, lib/*.py | Collects the change\n"
            "component tests | Tests | Tests | tests/** |\n"
            "edge dev -> cli | runs vchange pr N\n"
            "edge cli -> model | builds change\n"
            "edge  model  ->  repo  |  git CLI \n"
            "edge cli -> old\n")

    def test_every_line_type(self):
        m = graph.parse_model(self.TEXT)
        self.assertEqual(m["system"], {"id": "vchange", "name": "vchange"})
        self.assertEqual(m["people"], {"dev": {"name": "Developer / coding agent", "type": "Person"}})
        self.assertEqual(m["externals"]["repo"], {"name": "Git repository", "type": "External", "shape": "db"})
        self.assertEqual(m["externals"]["gh"], {"name": "GitHub / GitLab", "type": "External: gh, glab", "shape": ""})
        self.assertEqual(m["components"]["cli"], {"name": "CLI \u00b7 vchange", "type": "Component: Python",
                                                  "desc": "Parses commands"})
        self.assertEqual(m["components"]["tests"]["desc"], "")
        self.assertEqual(list(m["components"]), ["cli", "model", "tests"])  # line order
        self.assertEqual(m["edges"], {("dev", "cli"): "runs vchange pr N", ("cli", "model"): "builds change",
                                      ("model", "repo"): "git CLI", ("cli", "old"): ""})
        self.assertEqual(m["lines"][0], "system vchange | vchange")
        self.assertEqual(len(m["lines"]), 12)

    def test_globs_first_match_across_kinds(self):
        m = graph.parse_model(self.TEXT)
        comp = graph.mapper(m["rules"])
        self.assertEqual(comp("skill/scripts/vchange"), "cli")
        self.assertEqual(comp("skill/scripts/old.py"), "old")  # old line before the model glob
        self.assertEqual(comp("skill/scripts/x.py"), "model")
        self.assertEqual(comp("lib/a.py"), "model")
        self.assertEqual(comp("docs/a.md"), "docs")  # unmapped: the first folder
        self.assertEqual(graph.parse_archmap(self.TEXT), m["rules"])

    def test_hash_in_text_is_not_a_comment(self):  # S9.5: 'PR #1' was cut to 'PR'
        m = graph.parse_model("component a | C# app | Component | a/** | Fixes PR #1 and #2  # a note\n"
                              "#a full line comment\n  # an indented one\nb: b/** # old line note\n"
                              "edge a -> b | posts to issue #3\n")
        self.assertEqual(m["components"]["a"], {"name": "C# app", "type": "Component", "desc": "Fixes PR #1 and #2"})
        self.assertEqual(m["edges"], {("a", "b"): "posts to issue #3"})
        self.assertEqual([n for n, _ in m["rules"]], ["a", "b"])

    def test_model_line_with_no_bar_says_so(self):  # S9.5: it said "expected 'component: glob, glob'"
        with self.assertRaisesRegex(ValueError, r"line 1: 'person' needs 2 to 3 fields with '\|'"):
            graph.parse_model("person bob\n")

    def test_old_lines_only(self):
        m = graph.parse_model("api: src/**\ncomponent: lib/**\nedge: e/**\n")
        self.assertEqual(m["components"], {})
        self.assertEqual([n for n, _ in m["rules"]], ["api", "component", "edge"])

    def test_errors(self):
        for bad in ("person dev\n",  # needs a name: no '|'
                    "component x | X\n",  # too few fields
                    "external a | A | External | db | more\n",  # too many fields
                    "system a | A | B\n",
                    "edge a b | x\n",  # no ->
                    "component a | A | T | a/** | d\nedge a -> nope | x\n",  # unknown end
                    "person a | A\nperson a | B\n",  # same id twice
                    "component a b | A | T | x | d\n",  # an id has no space
                    "system a | A\nsystem b | B\n",  # S9.5: the 2nd one won with no error
                    "component a | A | T | a/** | d\nedge a -> a | x\n",  # an edge to itself is never drawn
                    "component a | A | T | a/** | d\ncomponent b | B | T | b/** | d\n"
                    "edge a -> b | x\nedge a -> b | y\n"):  # the 2nd label won with no error
            with self.assertRaises(ValueError, msg=bad):
                graph.parse_model(bad)


class Python(unittest.TestCase):
    def test_absolute_and_from(self):
        g = build({"a/m.py": "import b.x\nfrom c.y import f\nimport os\n",
                   "b/__init__.py": "", "b/x.py": "", "c/y.py": "def f(): pass\n"})
        self.assertEqual(set(g["edges"]), {("a", "b"), ("a", "c")})
        self.assertEqual(g["nodes"], {"a", "b", "c"})

    def test_submodule_name_and_prefix(self):
        g = build({"a/m.py": "from b import x\nimport c.d.e\n", "b/x.py": "", "c/d.py": ""})
        self.assertEqual(set(g["edges"]), {("a", "b"), ("a", "c")})

    def test_relative(self):
        files = {"p/sub/m.py": "from . import s\nfrom .. import t\nfrom ..q import r\nfrom . import nothing\n",
                 "p/sub/s.py": "", "p/t.py": "", "p/q.py": "", "p/sub/__init__.py": ""}
        tree = set(files)
        imps = graph.py_imports(files["p/sub/m.py"])
        got = graph.resolve("p/sub/m.py", imps, tree)
        self.assertEqual(got, {"p/sub/s.py": ("s",), "p/t.py": ("t",), "p/q.py": ("r",),
                               "p/sub/__init__.py": ("nothing",)})

    def test_src_layout_and_script_dir(self):
        g = build({"tools/run.py": "import pkg.core\nimport helper\n", "src/pkg/core.py": "",
                   "tools/helper.py": ""})
        self.assertEqual(set(g["edges"]), {("tools", "src")})

    def test_no_suffix_guessing(self):  # review #7: false edges are worse than missing edges
        g = build({"api/client.py": "import requests\n", "billing/run.py": "import config\n",
                   "tests/fixtures/requests.py": "X=1\n", "api/config.py": "DB=1\n",
                   "tests/t.py": "import to_html\nfrom pkg import mod\n",
                   "skill/scripts/to_html.py": "", "x/pkg/mod.py": ""})
        self.assertEqual(set(g["edges"]), set())

    def test_python_script_without_extension(self):
        g = build({"bin/tool": "#!/usr/bin/env python3\nimport lib.x\n", "lib/x.py": "",
                   "bin/notes": "import lib.x\n", "Makefile": "all:\n"})
        self.assertEqual(set(g["edges"]), {("bin", "lib")})
        self.assertFalse(graph.supported("README.md"))

    def test_syntax_error_ignored(self):
        self.assertEqual(graph.py_imports("def (:\n"), [])
        self.assertEqual(graph.py_imports("x = 1\0"), [])


class JS(unittest.TestCase):
    SRC = """import a from './a'
import { b,
  c } from "../lib/b";
export * from '../lib/c.js'
import '../style/x'
const d = require('../lib/d')
const e = await import('../lib/e')
import React from 'react'
const outside = require('../../../etc')
"""

    def test_regex(self):
        self.assertEqual(graph.js_imports(self.SRC),
                         ["./a", "../lib/b", "../lib/c.js", "../style/x", "../lib/d", "../lib/e",
                          "../../../etc"])

    def test_resolve(self):
        g = build({"web/app.ts": self.SRC, "web/a.tsx": "", "lib/b.ts": "", "lib/c.js": "",
                   "lib/d/index.js": "", "lib/e.mjs": "", "style/x.css": "", "README.md": ""})
        self.assertEqual(set(g["edges"]), {("web", "lib")})
        self.assertIn("(root)", g["nodes"])

    def test_comments_ignored(self):  # review #8
        src = ("// was: import { x } from '../legacy/old'\n"
               "/* import y from '../legacy/y'\n   require('../legacy/z') */\n"
               "const url = 'http://example.com/*'; import a from './a' // tail\n"
               "const t = `// not a comment ${1}`; import b from \"./b\"\n"
               "const s = 'it\\'s'; /* unterminated\nimport c from './c'\n")
        self.assertEqual(graph.js_imports(src), ["./a", "./b"])
        self.assertEqual(graph.strip_js_comments("a // x\nb"), "a \nb")

    def test_no_self_edges(self):
        g = build({"a/x.js": "import y from './y'", "a/y.js": ""})
        self.assertEqual(set(g["edges"]), set())


class Diff(unittest.TestCase):
    def g(self, nodes, edges):
        return {"nodes": set(nodes), "edges": {e: 1 for e in edges}}

    def test_statuses_and_hidden(self):
        base = self.g("abcxy", [("a", "b"), ("x", "y"), ("c", "x")])
        head = self.g("abdxy", [("a", "d"), ("x", "y"), ("c", "x")][:2] + [("b", "y")])
        d = graph.diff(base, head, {"a", "d"})
        self.assertEqual(d["nodes"], {"a": "changed", "b": "unchanged", "c": "removed",
                                      "d": "added", "y": "unchanged", "x": "unchanged"})
        self.assertEqual(d["edges"], {("a", "b"): "removed", ("a", "d"): "added",
                                      ("b", "y"): "added", ("c", "x"): "removed"})

    def test_untouched_neighbors_only(self):
        g = self.g("abcd", [("a", "b"), ("c", "d")])
        d = graph.diff(g, g, {"a"})
        self.assertEqual(d["nodes"], {"a": "changed", "b": "unchanged"})
        self.assertEqual(d["edges"], {("a", "b"): "unchanged"})

    def test_counts(self):  # S7.1: a changed count of file imports is a changed edge
        base = {"nodes": {"a", "b"}, "edges": {("a", "b"): 2}}
        head = {"nodes": {"a", "b"}, "edges": {("a", "b"): 3}}
        d = graph.diff(base, head, {"a"})
        self.assertEqual(d["edges"], {("a", "b"): "changed"})
        self.assertEqual(d["counts"], {("a", "b"): (2, 3)})


class Counts(unittest.TestCase):
    def test_file_imports_per_edge(self):
        g = build({"a/m.py": "import b.x\nimport b.y\nimport a.n\n", "a/n.py": "import b.x\n",
                   "b/x.py": "", "b/y.py": ""})
        self.assertEqual(g["edges"], {("a", "b"): 3})
        self.assertEqual(g["files"], {("a/m.py", "b/x.py"): ("b.x",), ("a/m.py", "b/y.py"): ("b.y",),
                                      ("a/m.py", "a/n.py"): ("a.n",), ("a/n.py", "b/x.py"): ("b.x",)})

    def test_names(self):  # S7.2: the imported names of each file edge
        g = build({"a/m.py": "from b.x import f, g\nfrom b import y\nfrom .n import k\nimport b.z as q\n",
                   "a/n.py": "", "b/__init__.py": "", "b/x.py": "", "b/y.py": "", "b/z.py": ""})
        self.assertEqual(g["files"], {("a/m.py", "b/x.py"): ("f", "g"), ("a/m.py", "b/y.py"): ("y",),
                                      ("a/m.py", "a/n.py"): ("k",), ("a/m.py", "b/z.py"): ("b.z",)})
        g = build({"w/app.ts": JS.SRC + "import type { T } from './t'\nimport D, * as ns from './u'\n"
                   "export { p as q, r } from './v'\nimport Z, { m } from './a'\n",
                   "w/a.ts": "", "w/t.ts": "", "w/u.ts": "", "w/v.ts": "", "lib/b.ts": "", "lib/c.js": "",
                   "lib/d.js": "", "lib/e.js": "", "style/x.css": ""})
        self.assertEqual(g["files"], {
            ("w/app.ts", "w/a.ts"): ("default", "m"), ("w/app.ts", "lib/b.ts"): ("b", "c"),
            ("w/app.ts", "lib/c.js"): ("*",),
            ("w/app.ts", "lib/d.js"): ("*",), ("w/app.ts", "lib/e.js"): ("*",),
            ("w/app.ts", "w/t.ts"): ("T",), ("w/app.ts", "w/u.ts"): ("*", "default"),
            ("w/app.ts", "w/v.ts"): ("p", "r")})


    def test_module_import_names_are_used_attributes(self):  # review #31
        g = build({"a/m.py": "import b.x\nimport b.z as q\nfrom b import y\nimport b.w\nfrom . import n\n"
                   "b.x.run(b.x.Cfg)\nq.go()\ny.k\nn.h()\nprint(b.w)\n",
                   "a/n.py": "", "b/__init__.py": "", "b/x.py": "", "b/y.py": "", "b/z.py": "", "b/w.py": ""})
        self.assertEqual(g["files"], {("a/m.py", "b/x.py"): ("Cfg", "run"), ("a/m.py", "b/z.py"): ("go",),
                                      ("a/m.py", "b/y.py"): ("k",), ("a/m.py", "a/n.py"): ("h",),
                                      ("a/m.py", "b/w.py"): ("b.w",)})

    def test_js_namespace_names_are_used_members(self):  # review #38
        g = build({"w/app.ts": "import * as L from './lib'\nimport * as N from './n'\nL.get(L.Cfg)\n",
                   "w/lib.ts": "", "w/n.ts": ""})
        self.assertEqual(g["files"], {("w/app.ts", "w/lib.ts"): ("Cfg", "get"), ("w/app.ts", "w/n.ts"): ("*",)})


class Doc(unittest.TestCase):  # review #41: the purpose line of a file node
    def test_doc_line(self):
        d = lambda path, text: graph.parse_file(path, text.encode())[1]
        self.assertEqual(d("a.py", '"""\n  Git calls: diff, ls-tree.\n\nMore."""\nimport os\n'), "Git calls: diff, ls-tree.")
        self.assertEqual(d("a.py", "import os\n"), "")
        self.assertEqual(d("a.py", "def (:\n"), "")
        self.assertEqual(d("bin/t", '#!/usr/bin/env python3\n"""CLI."""\n'), "CLI.")
        self.assertEqual(d("a.py", '"""' + "x" * 60 + '"""'), "x" * 44 + "\u2026")
        self.assertEqual(d("a.ts", "#!/usr/bin/env node\n// eslint-disable\n// HTTP client for the API.\nexport {}\n"),
                         "HTTP client for the API.")
        self.assertEqual(d("a.ts", "/**\n * Store of users.\n */\nexport {}\n"), "Store of users.")
        self.assertEqual(d("a.ts", "export const a = 1 // not a doc\n"), "")
        self.assertEqual(d("a.md", "# x\n"), "")
        self.assertEqual(graph.parse_file("a.py", b"import b\n")[0], graph.raw_imports("a.py", b"import b\n"))

class TestFiles(unittest.TestCase):
    def test_py_comment_when_no_docstring(self):  # S9.3: docstring or comment line
        self.assertEqual(graph.parse_file("a.py", b"#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n#\n# Does X.\nimport os\n")[1],
                         "Does X.")
        self.assertEqual(graph.parse_file("a.py", b"import os\n# late comment\n")[1], "")
        self.assertEqual(graph.parse_file("a.py", b"# only\n")[1], "only")
        self.assertEqual(graph.parse_file("a.py", b"#\n")[1], "")

    def test_is_test(self):
        for p in ("tests/x.py", "a/test/y.js", "src/__tests__/z.ts", "a/test_m.py", "m_test.py",
                  "w/a.test.tsx", "w/b.spec.js"):
            self.assertTrue(graph.is_test(p), p)
        self.assertEqual(graph.js_names(""), ("*",))
        for p in ("testing/x.py", "a/contest.py", "a/tests.py", "latest/x.js", "w/test.ts", "spec.md"):
            self.assertFalse(graph.is_test(p), p)

    def test_file_diff(self):
        base = {("a.py", "b.py"): ("f",), ("a.py", "c.py"): ("g",), ("x.py", "y.py"): ("h",),
                ("old.py", "b.py"): ("f",), ("tests/t.py", "a.py"): ("a",), ("a.py", "d.py"): ("k",)}
        head = {("a.py", "b.py"): ("f", "g"), ("a.py", "e.py"): ("e",), ("x.py", "y.py"): ("h",),
                ("new.py", "b.py"): ("f",), ("tests/t.py", "a.py"): ("a", "b"), ("a.py", "d.py"): ("k",)}
        d = graph.file_diff(base, head, {"a.py", "new.py"}, {"old.py": "new.py"})
        self.assertEqual(d, {("a.py", "b.py"): ("changed", ("+g",)), ("a.py", "c.py"): ("removed", ("g",)),
                             ("a.py", "d.py"): ("unchanged", ("k",)), ("a.py", "e.py"): ("added", ("e",)),
                             ("new.py", "b.py"): ("unchanged", ("f",))})


    def test_changed_edge_shows_name_delta(self):  # amber edge: +new −gone names
        d = graph.file_diff({("a.py", "b.py"): ("f", "g")}, {("a.py", "b.py"): ("f", "h", "i")}, {"a.py"})
        self.assertEqual(d, {("a.py", "b.py"): ("changed", ("+h", "+i", "\u2212g"))})

    def test_unresolved_import(self):  # review #35: the target is deleted, the importer did not change
        base = {("a/y.py", "b/old.py"): ("f", "g"), ("a/x.py", "b/old.py"): ("f",)}
        d = graph.file_diff(base, {}, {"b/old.py", "a/x.py"}, gone={"b/old.py"})
        self.assertEqual(d, {("a/y.py", "b/old.py"): ("removed", ("unresolved: f", "g")),
                             ("a/x.py", "b/old.py"): ("removed", ("f",))})

if __name__ == "__main__":
    unittest.main()
