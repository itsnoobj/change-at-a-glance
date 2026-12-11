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
        self.assertEqual(tm.label("a|b"), '"a#124;b"')  # safe in an edge label

    def test_ids(self):
        for name in ("api", "(root)", "a-b", "a_b", "pay", "pay_more"):
            self.assertRegex(tm.comp_id(name), r"^c_[0-9a-f]{10}$")
        self.assertNotEqual(tm.comp_id("a-b"), tm.comp_id("a_b"))

    def test_component_nodes_only(self):  # S5.1: no file nodes, no subgraphs
        files = [f(f"a/{i:02}.py", a=2, d=1, comp="a") for i in range(11)]
        files += [f("a/new.py", old="a/old.py", comp="a"), f("b/x.bin", a=None, d=None, status="added")]
        out = tm.render(model(files, nodes={"a": "changed", "b": "added"}, edges={("a", "b"): "added"}))
        self.assertNotIn("subgraph", out)
        self.assertNotIn(".py", out)
        self.assertIn(f'  {tm.comp_id("a")}["a · 12 files +23 −11"]', out)
        self.assertIn(f'  {tm.comp_id("b")}["b · 1 file +0 −0"]', out)
        self.assertEqual(len(re.findall(r"^  \w+\[", out, re.M)), 2)

    def test_empty(self):
        out = tm.markdown(model([]))
        self.assertIn("No import edges between these components.", out)
        self.assertNotIn("```mermaid", out)
        self.assertIn('empty["no import edges"]', tm.render(model([])))
        self.assertIn("0 files +0 −0", out)

    def test_colors_and_edges(self):
        files = [f("a/x.py", status="added"), f("b/y.py", status="removed")]
        nodes = {"a": "added", "b": "removed", "c": "unchanged", "d": "changed"}
        edges = {("a", "c"): "added", ("b", "c"): "removed", ("d", "c"): "unchanged"}
        out = tm.render(model(files, nodes, edges))
        self.assertTrue(out.startswith("flowchart TD\n"))  # S7.1: layers top to bottom
        self.assertIn("classDef added fill:#d1fae5,stroke:#059669,color:#111827", out)
        a, b, c, d = map(tm.comp_id, "abcd")
        self.assertIn(f"  {a} --> {c}\n  {b} -.-> {c}\n  {d} --> {c}\n", out)
        self.assertIn("linkStyle 0 stroke:#059669", out)
        self.assertIn("linkStyle 1 stroke:#dc2626", out)
        self.assertNotIn("linkStyle 2", out)
        self.assertIn(f'  {c}["c"]', out)
        self.assertIn(f"class {a} added", out)
        self.assertIn(f"class {b} removed", out)
        self.assertIn(f"class {c} unchanged", out)

    def test_counts_and_isolated(self):  # S7.1
        files = [f("a/x.py", a=2, d=1), f("d/y.py"), f("e/z.md", a=3, d=2), f("t/q.py", a=0, d=4)]
        nodes = {"a": "changed", "c": "unchanged", "d": "changed", "e": "changed", "t": "changed"}
        m = model(files, nodes, {("a", "c"): "added", ("d", "c"): "changed", ("c", "a"): "unchanged",
                                 ("a", "d"): "removed"})
        m["diff"]["counts"] = {("a", "c"): (0, 3), ("d", "c"): (2, 3), ("c", "a"): (1, 1), ("a", "d"): (2, 0)}
        out = tm.render(m)
        a, c, d, e = map(tm.comp_id, "acde")
        self.assertIn(f'  {a} -->|"3"| {c}\n  {a} -.->|"2"| {d}\n  {c} -->|"1"| {a}\n'
                      f'  {d} -->|"2→3"| {c}\n', out)
        self.assertIn("  linkStyle 3 stroke:#d97706,stroke-width:2px", out)
        self.assertNotIn(e, out)
        self.assertEqual(len(tm.EDGE_RE.findall(out)), 4)
        md = tm.markdown(m)
        self.assertIn("```\n\nNot in diagram (no imports to or from other components): e +3 −2 · t +0 −4\n", md)


def flow_model(files, edges, comp=None):
    m = model(files)
    m["flow"] = {"edges": edges, "comp": comp or {}}
    return m


class Flow(unittest.TestCase):  # S7.2
    def test_nodes_edges_notes(self):
        files = [f("cli/vchange", a=61, d=3), f("hosts/hosts.py", a=65, status="added"),
                 f("old/x.py", status="removed"), f("tickets.md", a=2, d=2, comp="(root)"),
                 f("tests/test_hosts.py", a=135), f("w/a.test.ts", a=1, d=1)]
        edges = {("cli/vchange", "hosts/hosts.py"): ("added", ("hosts",)),
                 ("cli/vchange", "git/gitio.py"): ("unchanged", ("gitio",)),
                 ("cli/vchange", "old/x.py"): ("removed", ("a", "b", "c", "d", "e")),
                 ("lib/u.py", "cli/vchange"): ("changed", ("main",))}
        m = flow_model(files, edges, {"git/gitio.py": "git", "lib/u.py": "lib"})
        nodes, shown, notes = tm.flow_view(m)
        self.assertEqual(set(nodes), {"cli/vchange", "hosts/hosts.py", "old/x.py", "git/gitio.py", "lib/u.py"})
        self.assertIsNone(nodes["git/gitio.py"])
        self.assertEqual(notes, ["Not in diagram (no imports): tickets.md +2 −2",
                                 "Tests changed: 2 files +136 −1"])
        out = tm.render_flow(m, nodes, shown)
        cli, hosts, gitio, x, u = (tm.node_id("f_", p) for p in
                                   ("cli/vchange", "hosts/hosts.py", "git/gitio.py", "old/x.py", "lib/u.py"))
        self.assertTrue(out.startswith("flowchart TD\n"))
        self.assertIn(f'  subgraph {tm.node_id("s_", "cli")}["cli{"#160;" * 14}"]\n    {cli}["vchange +61 −3"]\n  end\n', out)
        self.assertEqual(tm.group_label("x" * 40), '"' + "x" * 40 + "#160;" * 60 + '"')
        self.assertIn(f'    {gitio}["gitio.py"]\n', out)
        self.assertIn(f'  {cli} -->|"gitio"| {gitio}\n  {cli} -->|"hosts"| {hosts}\n'
                      f'  {cli} -.->|"a, b, c +2"| {x}\n  {u} -->|"main"| {cli}\n', out)
        self.assertIn("  linkStyle 1 stroke:#059669,stroke-width:2px\n  linkStyle 2 stroke:#dc2626,"
                      "stroke-width:2px\n  linkStyle 3 stroke:#d97706,stroke-width:2px\n"
                      "  linkStyle 0 stroke:#9ca3af\n", out)
        self.assertIn(f"  class {gitio},{u} unchanged\n", out)
        self.assertIn(f"  class {x} removed\n", out)
        self.assertNotIn("test", out)
        self.assertEqual(len(tm.EDGE_RE.findall(out)), 4)
        md = tm.flow_md(m)
        self.assertTrue(md.startswith(tm.FLOW_KEY + "\n\n```mermaid\n" + tm.INIT + "\nflowchart TD\n"))  # review #42
        self.assertEqual(tm.FLOW_KEY, "Arrow A → B: A imports B. Label: what A uses from B. Yellow = changed in"
                         " this change · grey = unchanged neighbour · green = new import · red dashed = removed import.")
        self.assertTrue(md.endswith("```\n\nNot in diagram (no imports): tickets.md +2 −2\n\n"
                                    "Tests changed: 2 files +136 −1\n"))

    def test_no_edges(self):
        m = flow_model([f("a/x.py"), f("tests/t.py")], {})
        self.assertEqual(tm.flow_md(m), "No import edges between these files.\n\n"
                         "Not in diagram (no imports): a/x.py +1 −0\n\nTests changed: 1 file +1 −0\n")
        self.assertEqual(tm.flow_md(model([])), "No import edges between these files.\n")

    def test_cap_keeps_biggest(self):
        files = [f(f"a/m{i:02}.py", a=i + 1) for i in range(30)] + [f(f"b/n{i:02}.md") for i in range(12)]
        edges = {(f"a/m{i:02}.py", f"lib/l{i:02}.py"): ("added", ("x",)) for i in range(30)}
        m = flow_model(files, edges)
        nodes, shown, notes = tm.flow_view(m)
        self.assertEqual(len(nodes), 40)
        self.assertEqual(sorted(p for p, v in nodes.items() if v)[0], "a/m10.py")  # m29..m10 kept
        self.assertEqual(len(shown), 20)
        self.assertEqual(notes[1], "Only the 20 biggest of 30 linked files are shown (max 40 file nodes, 60 edges).")
        self.assertTrue(notes[0].endswith("b/n09.md +1 −0 · +2 more +2 −0"))
        self.assertEqual(tm.flow_view(m), tm.flow_view(m))  # deterministic

    def test_cap_holds_for_a_hub(self):  # review #32, S9.6: one file with 80 importers
        edges = {(f"app/m{i:02}.py", "lib/util.py"): ("unchanged", ("f",)) for i in range(80)}
        edges["app/new.py", "lib/util.py"] = ("added", ("g",))
        m = flow_model([f("lib/util.py")], edges)
        nodes, shown, notes = tm.flow_view(m)
        self.assertEqual(sorted(p for p in nodes if not tm.is_group(p)),
                         ["app/m00.py", "app/m01.py", "app/new.py", "lib/util.py"])  # a changed edge first
        g = tm.group_key("app", "in", "lib/util.py")
        self.assertEqual(nodes[g], 78)
        self.assertIn(((g, "lib/util.py"), ("unchanged", ("+78",))), shown)
        self.assertEqual(notes, [])
        out = tm.render_flow(m, nodes, shown)
        self.assertIn(f'    {tm.node_id("g_", g)}["app · 78 files"]\n', out)
        self.assertIn(f'  {tm.node_id("g_", g)} -->|"+78"| {tm.node_id("f_", "lib/util.py")}\n', out)

    def test_edge_cap(self):  # review #33: 30 files that import each other
        files = [f(f"p/m{i:02}.py", a=100 - i) for i in range(30)]
        edges = {(a["path"], b["path"]): ("added", ("A",)) for a in files for b in files if a != b}
        nodes, shown, notes = tm.flow_view(flow_model(files, edges))
        self.assertEqual(len(shown), 56)  # 8 files, 8 * 7 edges
        self.assertEqual(notes, ["Only the 8 biggest of 30 linked files are shown (max 40 file nodes, 60 edges)."])
        edges = {(f"a/m{i:02}.py", "lib/hub.py"): ("unchanged", ("f",)) for i in range(39)}
        edges.update({(f"a/m{i:02}.py", f"a/m{j:02}.py"): ("unchanged", ("g",)) for i in range(39) for j in range(i)})
        nodes, shown, notes = tm.flow_view(flow_model([f("lib/hub.py")], edges))
        self.assertLessEqual(len(shown), tm.MAX_FLOW_EDGES)
        self.assertEqual(nodes[tm.group_key("a", "in", "lib/hub.py")], 36)  # S9.6: 3 shown, 36 in a group

    def test_neighbour_cap(self):  # S9.6: max 3 grey neighbours per changed file, the rest per component
        edges = {(f"app/m{i:02}.py", "lib/hub.py"): ("unchanged", ("f",)) for i in range(30)}
        edges.update({(f"web/w{i}.py", "lib/hub.py"): ("added", ("f",)) for i in range(10)})
        edges.update({("lib/hub.py", f"vendor/v{i}.py"): ("unchanged", ("v",)) for i in range(2)})
        edges["web/w0.py", "lib/hub.py"] = ("unchanged", ("f",))
        m = flow_model([f("lib/hub.py"), f("app/m00.py")], edges)
        nodes, shown, notes = tm.flow_view(m)
        grey = [p for p, v in nodes.items() if v is None]
        self.assertEqual(grey, ["web/w1.py", "web/w2.py", "web/w3.py"])  # changed edges first
        self.assertEqual({p: n for p, n in nodes.items() if tm.is_group(p)},
                         {tm.group_key("app", "in", "lib/hub.py"): 29, tm.group_key("vendor", "out", "lib/hub.py"): 2,
                          tm.group_key("web", "in", "lib/hub.py"): 7})
        labels = {e: v for e, v in shown if tm.is_group(e[0]) or tm.is_group(e[1])}
        self.assertEqual(labels[tm.group_key("web", "in", "lib/hub.py"), "lib/hub.py"], ("changed", ("+7",)))
        self.assertEqual(labels["lib/hub.py", tm.group_key("vendor", "out", "lib/hub.py")], ("unchanged", ("+2",)))
        out = tm.render_flow(m, nodes, shown)
        app = tm.node_id("g_", tm.group_key("app", "in", "lib/hub.py"))
        self.assertIn(f'    {app}["app · 29 files"]\n', out)  # in the app subgraph (m00 is there)
        vend = tm.node_id("g_", tm.group_key("vendor", "out", "lib/hub.py"))
        self.assertIn(f'\n  {vend}["vendor · 2 files"]\n', out)  # no vendor file node: no subgraph
        self.assertRegex(out, rf"\n  class [^\n]*{app}[^\n]* unchanged\n")

    def test_rank_guard(self):  # S9.6: a rank with more than 8 nodes -> flowchart LR
        wide = "flowchart TD\n" + "".join(f"  f_{i}[\"x\"]\n" for i in range(10)) \
            + "".join(f"  f_h -->|\"a\"| f_{i}\n" for i in range(9)) + "  f_9 ==> f_h\n"
        self.assertEqual(tm.max_rank(wide), 9)
        self.assertTrue(tm.shape(wide).startswith("flowchart LR\n"))
        narrow = "flowchart TD\n  f_a --> f_b\n  f_b --> f_c\n  f_c --> f_a\n"  # a cycle is OK
        self.assertEqual(tm.max_rank(narrow), 1)
        self.assertEqual(tm.shape(narrow), narrow)
        self.assertEqual(tm.fence(narrow), "```mermaid\n" + tm.INIT + "\n" + narrow + "```")
        self.assertEqual(tm.INIT, '%%{init: {"flowchart": {"useMaxWidth": false}}}%%')

    def test_same_file_names(self):  # review #34: three __init__.py in one component
        edges = {("api/main.py", f"api/{d}/__init__.py"): ("added", ("X",)) for d in ("users", "orders")}
        edges["api/main.py", "api/x/users/__init__.py"] = ("added", ("X",))
        m = flow_model([f("api/main.py")], edges)
        out = tm.render_flow(m, *tm.flow_view(m)[:2])
        for text in ("main.py +1 −0", "orders/__init__.py", "api/users/__init__.py", "x/users/__init__.py"):
            self.assertIn(f'["{text}"]', out)
        m = flow_model([f("a/m0.py")], {("a/m0.py", "b/m0.py"): ("added", ("X",))})
        self.assertIn('["m0.py"]', tm.render_flow(m, *tm.flow_view(m)[:2]))  # the subgraph tells them apart
        self.assertEqual(tm.short_names(["a/x.py", "b/a/x.py", "c"]),
                         {"a/x.py": "a/x.py", "b/a/x.py": "b/a/x.py", "c": "c"})

    def test_doc_line_on_node(self):  # review #41
        m = flow_model([f("a/x.py")], {("a/x.py", "b/y.py"): ("added", ("f",))})
        m["flow"]["doc"] = {"b/y.py": "Store <of> \"users\""}
        out = tm.render_flow(m, *tm.flow_view(m)[:2])
        self.assertIn('["y.py<br/><small>Store #lt;of#gt; #quot;users#quot;</small>"]', out)
        self.assertIn('["x.py +1 −0"]', out)

    def test_component_key(self):  # review #42
        m = model([f("a/x.py"), f("b/y.py")], {"a": "changed", "b": "changed"}, {("a", "b"): "added"})
        md = tm.components_md(m, tm.fit(m))
        self.assertTrue(md.startswith(tm.COMP_KEY + "\n\n```mermaid\n"))
        self.assertIn("files in A import files in B", tm.COMP_KEY)
        self.assertNotIn("Arrow", tm.components_md(model([f("a/x.py")]), "x"))

    def test_moved_file(self):  # review #36
        files = [f("c/util.py", a=0, old="a/util.py"), f("a/new.py", a=0, old="a/old.py"), f("c/z.py", a=0, old="a/y.py")]
        edges = {("a/x.py", p["path"]): ("unchanged", ("f",)) for p in files}
        m = flow_model(files, edges)
        out = tm.render_flow(m, *tm.flow_view(m)[:2])
        for text in ("util.py +0 −0 ← a/", "new.py +0 −0 ← old.py", "z.py +0 −0 ← a/y.py"):
            self.assertIn(f'["{text}"]', out)
        self.assertEqual(tm.moved(f("c/r.py", old="r.py")), " ← ./")

    def test_names_text(self):
        self.assertEqual(tm.names_text(("a",)), "a")
        self.assertEqual(tm.names_text(("a", "b", "c")), "a, b, c")
        self.assertEqual(tm.names_text(("a", "b", "c", "d")), "a, b, c +1")
        self.assertEqual(tm.names_text(("x" * 30, "y" * 31)), "x" * 30 + ", " + "y" * 29 + "…")  # review #37


class Sections(unittest.TestCase):  # S7.3
    def test_flow_dropped_first(self):
        files = [f("a/x.py", a=5), f("b/y.py")]
        m = flow_model(files, {("a/x.py", "b/y.py"): ("added", ("y",))})
        m["diff"] = {"nodes": {"a": "changed", "b": "changed"}, "edges": {("a", "b"): "added"},
                     "counts": {("a", "b"): (0, 1)}}
        full = tm.markdown(m, files=True)
        self.assertEqual(full.count("```mermaid"), 2)
        self.assertEqual(m["reduced"], "")
        comp = len(tm.components_md(m, tm.render(m)))
        out = tm.markdown(m, budget=comp + 10, files=True)
        self.assertEqual(out.count("```mermaid"), 1)
        self.assertIn("### File flow\n\nNot shown: the two diagrams are larger than", out)
        self.assertIn(f" · reduced to fit {comp + 10:,} chars: file flow diagram dropped", out.splitlines()[0])
        self.assertIn("### Files\n", out)
        big_model_text = tm.markdown(big_model(), budget=2000)
        self.assertIn("components, file flow diagram dropped", big_model_text.splitlines()[0])


class PrBody(unittest.TestCase):  # S9.4: summary, ### Architecture, file flow in <details>, no table
    def m(self):
        files = [f("a/x.py", a=5), f("b/y.py")]
        m = flow_model(files, {("a/x.py", "b/y.py"): ("added", ("y",))})
        m["diff"] = {"nodes": {"a": "changed", "b": "changed"}, "edges": {("a", "b"): "added"},
                     "counts": {("a", "b"): (0, 1)}}
        return m

    def test_parts(self):
        m = self.m()
        out = tm.pr_body(m)
        first, rest = out.split("\n", 1)
        self.assertTrue(first.startswith("vchange x..y: 2 files"))
        self.assertTrue(rest.startswith("\n### Architecture\n\n" + tm.COMP_KEY + "\n\n```mermaid\n"))
        self.assertIn("\n<details><summary>File flow</summary>\n\n" + tm.FLOW_KEY + "\n\n```mermaid\n", out)
        self.assertTrue(out.endswith("```\n\n</details>\n"))
        self.assertNotIn("| component | file |", out)
        self.assertNotIn("Legend:", out)
        self.assertEqual(out, tm.pr_body(self.m()))

    def test_flow_dropped_first(self):
        m = self.m()
        comp = len(tm.components_md(m, tm.render(m)))
        out = tm.pr_body(m, budget=comp + 10)
        self.assertEqual(out.count("```mermaid"), 1)
        self.assertNotIn("<details>", out)
        self.assertIn("\nNot shown: the two diagrams are larger than", out)
        self.assertIn("file flow diagram dropped", out.splitlines()[0])


class Table(unittest.TestCase):
    def test_table_rows(self):
        files = [f("b/z.py", a=3, d=2, comp="b_x"), f("a/n|ew.py", old="a/o*ld.py", comp="a"),
                 f("a/x.bin", a=None, d=None, comp="a")]
        sub = f("a/sub", a=0, d=0, comp="a")
        sub["submodule"] = ("1" * 40, "2" * 40)
        files.append(sub)
        out = tm.table(model(files))
        self.assertEqual(out.splitlines(), [
            "| component | file | +/− |", "|---|---|---|",
            "| b\\_x | `b/z.py` | +3 \u22122 |",
            "| a | `a/o*ld.py` \u2192 `a/n\\|ew.py` | +1 \u22120 |",
            "| a | `a/sub` | submodule 1111111\u21922222222 |",
            "| a | `a/x.bin` | binary |"])
        self.assertEqual(tm.table(model([])), "")
        self.assertEqual(tm.md_code("a`b``c"), "```a`b``c```")
        self.assertEqual(tm.md_code("`x\ny"), "`` `x y ``")

    def test_table_cap(self):
        files = [f(f"a/{i:03}.py", a=1, d=1) for i in range(60)]
        rows = tm.table(model(files)).splitlines()
        self.assertEqual(len(rows), 2 + 50 + 1)
        self.assertEqual(rows[-1], "| … | +10 more files | +10 −10 |")

    def test_table_cap_keeps_big_files(self):  # review #24: biggest first, then by path
        files = [f(f"a/t{i:02}.txt") for i in range(60)] + [f("z/core.py", a=900, d=1)]
        rows = tm.table(model(files)).splitlines()
        self.assertEqual(rows[2], "| z | `z/core.py` | +900 \u22121 |")
        self.assertEqual(rows[3], "| a | `a/t00.txt` | +1 \u22120 |")
        self.assertEqual(rows[-1], "| … | +11 more files | +11 \u22120 |")
        shown = [r for r in rows[2:-1]]
        self.assertEqual(len(shown), 50)
        self.assertEqual(len(set(shown)), 50)
        self.assertNotIn("a/t49.txt", "\n".join(shown))  # t49..t59 are only in the "more" row

    def test_markdown_with_table(self):
        out = tm.markdown(model([f("a/x.py")]), files=True)
        self.assertTrue(out.endswith("\n\n### Components\n\nNo import edges between these components.\n\n"
                                     "Not in diagram (no imports to or from other components): a +1 −0\n\n### File flow\n\n"
                                     "No import edges between these files.\n\nNot in diagram (no imports): a/x.py +1 −0\n\n"
                                     "### Files\n\n| component | file | +/− |\n|---|---|---|\n| a | `a/x.py` | +1 −0 |\n"))
        self.assertNotIn("| component", tm.markdown(model([f("a/x.py")])))


def big_model(fan=9, comps=50):
    """Like the repo of review #2: many components x 10 files, many import edges."""
    names = [f"service_{c:03}_component_with_a_long_name" for c in range(comps)]
    files = [f(f"{n}/src/handlers/internal/module_{i}.py", a=3, comp=n, status="added")
             for n in names for i in range(10)]
    m = model(files, nodes={n: "added" for n in names})
    m["diff"]["edges"] = {(a, names[(k * 7 + j) % comps]): "added"
                          for k, a in enumerate(names) for j in range(1, fan)}
    for g in range(10):  # grey neighbors
        m["diff"]["nodes"][f"lib_{g}"] = "unchanged"
        m["diff"]["edges"][(names[g], f"lib_{g}")] = "unchanged"
    return m


class Budget(unittest.TestCase):  # review #2
    def test_fits_without_reduction(self):
        m = big_model()
        self.assertEqual(tm.fit(m), tm.render(m))
        self.assertEqual(m["reduced"], "")

    def test_steps_in_order(self):
        m = big_model()
        full, grey = len(tm.render(m)), len(tm.render(m, hide_grey=True))
        self.assertLess(grey, full)
        text = tm.fit(m, budget=grey)
        self.assertEqual(m["reduced"], f"reduced to fit {grey:,} chars, 499 edges: unchanged neighbors hidden")
        self.assertNotIn('"lib_0"', text)
        text = tm.fit(m, budget=2000)
        self.assertLessEqual(len(text), 2000)
        self.assertRegex(m["reduced"], r", only the \d+ biggest of 50 components$")
        out = tm.markdown(m, budget=2000)
        self.assertIn("· reduced to fit 2,000 chars, 499 edges: ", out.splitlines()[0])

    def test_edge_limit(self):  # Mermaid refuses 500 edges
        m = big_model(fan=23)
        text = tm.fit(m)
        self.assertLessEqual(len(text), tm.BUDGET)
        self.assertLessEqual(len(tm.EDGE_RE.findall(text)), tm.MAX_EDGES)
        self.assertIn("biggest of 50 components", m["reduced"])
        self.assertEqual(text.count("linkStyle"), 1)  # one line per edge status


NASTY = ["`x`.py", 'q"t.py', "#35;.py", "a&b;c.py", "<b>.py", "x|y.py", "%%c.py", "a:::b.py",
         "a-->b.py", "a]b).py", "{c}.py", "end", "a\\b.py", "é ✓.py", "*x*.py", "nl\nx.py",
         "'q'.py", "&amp;.py"]


def chrome():
    hits = glob.glob(os.path.expanduser("~/.cache/puppeteer/chrome-headless-shell/*/*/chrome-headless-shell"))
    return os.environ.get("PUPPETEER_EXECUTABLE_PATH") or (sorted(hits)[0] if hits else None)


@unittest.skipUnless(shutil.which("mmdc") and chrome(), "needs mmdc and headless Chrome")
class MermaidRenders(unittest.TestCase):
    def test_nasty_labels_render(self):  # review #4: one bad component name must not break the diagram
        files = [f(f"{n}/{n}", comp=n) for n in NASTY]
        with tempfile.TemporaryDirectory() as d:
            src, svg = os.path.join(d, "x.mmd"), os.path.join(d, "x.svg")
            with open(src, "w", encoding="utf-8") as fh:
                m = model(files, edges={(a, b): s for a, b, s in zip(
                    NASTY, NASTY[1:], ["added", "removed", "changed", "unchanged"] * 5)})
                m["diff"]["counts"] = {e: (1, 2) for e in m["diff"]["edges"]}
                fh.write(tm.render(m))
            p = subprocess.run(["mmdc", "-q", "-i", src, "-o", svg], capture_output=True, text=True,
                               env={**os.environ, "PUPPETEER_EXECUTABLE_PATH": chrome()})
            self.assertEqual(p.returncode, 0, p.stderr[-500:])
            with open(svg, encoding="utf-8") as fh:
                self.assertNotIn("Syntax error", fh.read())

    def test_nasty_flow_renders(self):  # S7.2: nasty file, component and imported names
        files = [f(f"{n}/{n}", comp=n, status=s) for n, s in zip(NASTY, ["added", "removed", "changed"] * 6)]
        edges = {(a["path"], b["path"]): (s, (a["path"], "*", "default", "x|y"))
                 for a, b, s in zip(files, files[1:] + [f("grey/end")], ["added", "removed", "changed", "unchanged"] * 5)}
        m = flow_model(files, edges, {"grey/end": "end"})
        nodes, shown, _ = tm.flow_view(m)
        with tempfile.TemporaryDirectory() as d:
            src, svg = os.path.join(d, "x.mmd"), os.path.join(d, "x.svg")
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(tm.render_flow(m, nodes, shown))
            p = subprocess.run(["mmdc", "-q", "-i", src, "-o", svg], capture_output=True, text=True,
                               env={**os.environ, "PUPPETEER_EXECUTABLE_PATH": chrome()})
            self.assertEqual(p.returncode, 0, p.stderr[-500:])
            with open(svg, encoding="utf-8") as fh:
                self.assertNotIn("Syntax error", fh.read())


if __name__ == "__main__":
    unittest.main()
