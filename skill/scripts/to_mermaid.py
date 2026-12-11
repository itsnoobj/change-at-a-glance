"""Render the change model as Mermaid flowcharts and a file table (deterministic)."""
import hashlib
import re

import change
import graph
import to_c4

BUDGET = 50_000  # chars of Mermaid: Mermaid's default maxTextSize; GitHub bodies max 65,536
MAX_EDGES = 499  # Mermaid's default maxEdges is 500 and it refuses 500
MAX_ROWS = 50  # file rows in the Markdown table under the diagram
MAX_FILES = 40  # file nodes in the file flow diagram
MAX_FLOW_EDGES = 60  # file edges in the file flow diagram: more cannot be read
MAX_NAMES = 3  # imported names on one file edge, then +k
NAME_MAX = 30  # chars of one imported name on a file edge
MAX_LISTED = 10  # files in the "Not in diagram" line, then +k more
EDGE_RE = re.compile(r"^  [cfpx]_\w+ (?:--|-\.-|==)>(?:\|[^|\n]*\|)? [cfpx]_\w+$", re.M)
STYLE = {"added": "fill:#d1fae5,stroke:#059669,color:#111827",
         "removed": "fill:#fee2e2,stroke:#dc2626,color:#111827",
         "changed": "fill:#fef3c7,stroke:#d97706,color:#111827",
         "unchanged": "fill:#f3f4f6,stroke:#9ca3af,color:#4b5563"}
EDGE = {"added": "stroke:#059669,stroke-width:2px",
        "removed": "stroke:#dc2626,stroke-width:2px",
        "changed": "stroke:#d97706,stroke-width:2px"}
FLOW_EDGE = dict(EDGE, unchanged="stroke:#9ca3af")
GROUP = "fill:#ffffff,stroke:#d1d5db,color:#374151"
COMP_KEY = ("Arrow A → B: files in A import files in B. Label: the number of file imports."
            " Yellow = changed · grey = unchanged neighbour · green = new · red dashed = removed.")
FLOW_KEY = ("Arrow A → B: A imports B. Label: what A uses from B. Yellow = changed in this change"
            " · grey = unchanged neighbour · green = new import · red dashed = removed import.")
MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|~#&])")


def label(text):
    """A quoted Mermaid label that is safe for any text."""
    for a, b in (("#", "#35;"), ('"', "#quot;"), ("<", "#lt;"), (">", "#gt;"),
                 ("`", "#96;"), ("&", "#38;"), ("|", "#124;"), ("\n", "#10;"), ("\r", "#13;")):
        text = text.replace(a, b)
    return f'"{text}"'


def comp_id(name):
    """Stable node ID for a component: a prefix plus a short sha1 (no name text, so no clash)."""
    return node_id("c_", name)


def node_id(prefix, name):
    """Stable node ID: a prefix plus a short sha1 of the name."""
    return prefix + hashlib.sha1(name.encode()).hexdigest()[:10]


def size(f):
    """Lines changed in a file (0 for binary)."""
    return (f["added"] or 0) + (f["deleted"] or 0)


def comp_label(name, files):
    """'name · N files +A −D', or only the name for a component with no changed file."""
    if not files:
        return name
    return f"{name} · {len(files)} file{'' if len(files) == 1 else 's'} {change.sum_lines(files)}"


def view(ch, hide_grey=False, keep=None):
    """(nodes, edges, isolated) of the component diagram.

    hide_grey: drop unchanged neighbors; keep: only these components.
    A component with no edge in the diagram is not a node: it is in isolated.
    """
    nodes = dict(ch["diff"]["nodes"])
    if hide_grey:
        nodes = {c: s for c, s in nodes.items() if s != "unchanged"}
    if keep is not None:
        nodes = {c: s for c, s in nodes.items() if c in keep}
    edges = [e for e in sorted(ch["diff"]["edges"]) if e[0] in nodes and e[1] in nodes]
    linked = {c for e in edges for c in e}
    return ({c: s for c, s in nodes.items() if c in linked}, edges,
            sorted(c for c in nodes if c not in linked))


def edge_text(status, counts):
    """The label of a component edge: its count of file imports ('2→3' if it changed)."""
    if counts is None:
        return ""
    nb, nh = counts
    n = f"{nb}\u2192{nh}" if status == "changed" else str(nb if status == "removed" else nh)
    return f"|{label(n)}|"


def render(ch, hide_grey=False, keep=None):
    """Mermaid text (no fence): one node per component, import edges between them.

    hide_grey: drop unchanged neighbors; keep: only these components.
    A component with no edge is left out (see view()).
    """
    out = ["flowchart TD"]
    out += [f"  classDef {k} {v}" for k, v in STYLE.items()]
    comps = ch["components"]
    nodes, edges, _ = view(ch, hide_grey, keep)
    classes = {k: [] for k in STYLE}
    if not nodes:
        out.append(f"  empty[{label('no import edges')}]")
    for name in sorted(nodes):
        classes[nodes[name]].append(comp_id(name))
        out.append(f"  {comp_id(name)}[{label(comp_label(name, comps.get(name, [])))}]")
    styles = {k: [] for k in EDGE}
    counts = ch["diff"].get("counts", {})
    for i, (a, b) in enumerate(edges):
        s = ch["diff"]["edges"][(a, b)]
        arrow = "-.->" if s == "removed" else "-->"
        out.append(f"  {comp_id(a)} {arrow}{edge_text(s, counts.get((a, b)))} {comp_id(b)}")
        if s in EDGE:
            styles[s].append(str(i))
    out += [f"  linkStyle {','.join(ix)} {EDGE[k]}" for k, ix in styles.items() if ix]
    out += [f"  class {','.join(ids)} {k}" for k, ids in classes.items() if ids]
    return "\n".join(out) + "\n"


def fits(text, budget):
    return len(text) <= budget and len(EDGE_RE.findall(text)) <= MAX_EDGES


def fit(ch, budget=BUDGET):
    """Mermaid text of at most budget chars and MAX_EDGES edges.

    Step 1 hides unchanged neighbors; step 2 keeps only the components with
    the most changed lines. Sets ch["reduced"] to a note for the summary
    line ("" if nothing was reduced), and ch["view"] to the view() arguments.
    """
    draw = to_c4.render if to_c4.has_model(ch) else render
    args = (False, None)
    text, notes = draw(ch), []
    if not fits(text, budget):
        notes.append("unchanged neighbors hidden")
        args = (True, None)
        text = draw(ch, *args)
    if not fits(text, budget):  # last resort: the components with the most changed lines
        nodes = ch["diff"]["nodes"]
        names = sorted((c for c, s in nodes.items() if s != "unchanged"),
                       key=lambda c: (-sum(size(f) for f in ch["components"].get(c, [])), c))
        k = len(names)
        while k > 0 and not fits(text, budget):
            k = k * 3 // 4
            args = (True, set(names[:k]))
            text = draw(ch, *args)
        notes.append(f"only the {k} biggest of {len(names)} components")
    ch["reduced"] = f"reduced to fit {budget:,} chars, {MAX_EDGES} edges: " + ", ".join(notes) if notes else ""
    ch["view"] = args
    return text


def not_shown(items, cap=None, why="no imports"):
    """'Not in diagram (no imports): a +1 −0 · b +2 −2' for [(name, files)], or ''.

    cap: max names, then '+K more'. why: the text in the parentheses.
    """
    items = [(n, fs) for n, fs in items if fs]
    if not items:
        return ""
    shown = items[:cap] if cap else items
    more = items[len(shown):]
    return f"Not in diagram ({why}): " + " \u00b7 ".join(
        [f"{md_cell(n)} {change.sum_lines(fs)}" for n, fs in shown]
        + ([f"+{len(more)} more {change.sum_lines([f for _, fs in more for f in fs])}"] if more else []))


def components_md(ch, text):
    """The component diagram as Markdown: the fence (none if it has no edge), then
    the line of the components that are not in it. text: from fit().
    With a model in arch.map: the C4-style diagram (to_c4.markdown)."""
    if to_c4.has_model(ch):
        return to_c4.markdown(ch, text)
    _, edges, isolated = view(ch, *ch.get("view", (False, None)))
    out = [COMP_KEY, "```mermaid\n" + text + "```"] if edges else ["No import edges between these components."]
    note = not_shown(((c, ch["components"].get(c, [])) for c in isolated),
                     why="no imports to or from other components")
    return "\n\n".join(out + ([note] if note else [])) + "\n"


def names_text(names):
    """The label of a file edge: max MAX_NAMES imported names (each max
    NAME_MAX chars), then +k."""
    more = len(names) - MAX_NAMES
    cut = [n if len(n) <= NAME_MAX else n[:NAME_MAX - 1] + "\u2026" for n in names[:MAX_NAMES]]
    return ", ".join(cut) + (f" +{more}" if more > 0 else "")


def flow_view(ch, cap=MAX_FILES, edge_cap=MAX_FLOW_EDGES):
    """(nodes, edges, notes) of the file flow diagram.

    nodes: {path: changed file dict, or None for an unchanged neighbor};
    edges: [((a, b), (status, names))]; notes: Markdown lines for under it.
    Test files are left out. Over cap nodes: only the changed files with
    the most changed lines (and their neighbors) are kept; the same over
    edge_cap edges.
    """
    files = {f["path"]: f for f in ch["files"]}
    tests = [f for f in ch["files"] if graph.is_test(f["path"])]
    flow = ch.get("flow", {}).get("edges", {})
    linked = {p for e in flow for p in e}
    cands = sorted((f for p, f in files.items() if p in linked and not graph.is_test(p)),
                   key=lambda f: (-size(f), f["path"]))
    links = lambda ps: sum(1 for a, b in flow if a in ps and b in ps)
    nodes, cut = {}, []
    for k, f in enumerate(cands):
        p = f["path"]
        mine = sorted((e for e in flow if p in e), key=lambda e: (flow[e][0] == "unchanged", e))
        more = [q for e in mine for q in e if q not in files]
        more = [q for i, q in enumerate(more) if q not in nodes and q not in more[:i]]
        if k and (len(nodes) + len(more) + 1 > cap or links(set(nodes) | set(more) | {p}) > edge_cap):
            break
        nodes[p] = f
        n = 0  # only the first file can be cut: a hub with many neighbors
        while n < len(more) and len(nodes) < cap and links(set(nodes) | {more[n]}) <= edge_cap:
            nodes[more[n]] = None
            n += 1
        if n < len(more):
            cut.append(f"Not shown: {len(more) - n} more files that import or are imported by {md_cell(p)}.")
    edges = [(e, v) for e, v in sorted(flow.items()) if e[0] in nodes and e[1] in nodes]
    kept = sum(1 for f in nodes.values() if f)
    rest = sorted((f for p, f in files.items() if p not in linked and not graph.is_test(p)),
                  key=lambda f: f["path"])
    notes = [not_shown([(f["path"], [f]) for f in rest], MAX_LISTED)] + cut
    if kept < len(cands):
        notes.append(f"Only the {kept} biggest of {len(cands)} linked files are shown"
                     f" (max {cap} file nodes, {edge_cap} edges).")
    if tests:
        notes.append(f"Tests changed: {len(tests)} file{'' if len(tests) == 1 else 's'}"
                     f" {change.sum_lines(tests)}")
    return nodes, edges, [n for n in notes if n]


def short_names(paths):
    """{path: the shortest path suffix (whole folders) that no other path ends with}."""
    paths = list(paths)
    out = {}
    for p in paths:
        parts = p.split("/")
        for k in range(1, len(parts) + 1):
            s = "/".join(parts[-k:])
            if not any(q != p and (q == s or q.endswith("/" + s)) for q in paths):
                break
        out[p] = s
    return out


def moved(f):
    """' ← a/' (other folder), ' ← old.py' (other name) or ' ← a/old.py' for a
    renamed file, else ''."""
    old, new = f["old"].rsplit("/", 1), f["path"].rsplit("/", 1)
    if f["old"] == f["path"]:
        return ""
    if old[-1] == new[-1]:
        return " \u2190 " + (old[0] + "/" if len(old) > 1 else "./")
    if old[:-1] == new[:-1]:
        return " \u2190 " + old[-1]
    return " \u2190 " + f["old"]


def render_flow(ch, nodes, edges):
    """Mermaid text (no fence) of the file flow: files grouped by component,
    import edges labelled with the imported names."""
    comp = ch.get("flow", {}).get("comp", {})
    out = ["flowchart TD"] + [f"  classDef {k} {v}" for k, v in STYLE.items()]
    groups, classes = {}, {k: [] for k in STYLE}
    for p, f in nodes.items():
        groups.setdefault(f["component"] if f else comp.get(p, graph.component(p)), []).append(p)
    docs = ch.get("flow", {}).get("doc", {})
    short = {p: s for g in groups.values() for p, s in short_names(g).items()}  # unique in its subgraph
    for name in sorted(groups):
        out.append(f"  subgraph {node_id('s_', name)}[{group_label(name)}]")
        for p in sorted(groups[name]):
            f = nodes[p]
            text = label(short[p] + (f" {change.fmt_lines(f)}" if f else "") + (moved(f) if f else ""))
            if docs.get(p):  # the purpose line, small, under the name
                text = text[:-1] + "<br/><small>" + label(docs[p])[1:-1] + '</small>"'
            out.append(f"    {node_id('f_', p)}[{text}]")
            classes[f["status"] if f else "unchanged"].append(node_id("f_", p))
        out.append("  end")
    styles = {k: [] for k in FLOW_EDGE}
    for i, ((a, b), (s, names)) in enumerate(edges):
        arrow = "-.->" if s == "removed" else "-->"
        out.append(f"  {node_id('f_', a)} {arrow}|{label(names_text(names))}| {node_id('f_', b)}")
        styles[s].append(str(i))
    out += [f"  linkStyle {','.join(ix)} {FLOW_EDGE[k]}" for k, ix in styles.items() if ix]
    out += [f"  class {','.join(ids)} {k}" for k, ids in classes.items() if ids]
    out += [f"  style {node_id('s_', name)} {GROUP}" for name in sorted(groups)]
    return "\n".join(out) + "\n"


def group_label(name):
    """The title of a component subgraph. Mermaid centers it, and an arrow into a
    centered node goes through it: trailing no-break spaces move the text left."""
    return label(name)[:-1] + "#160;" * min(2 * len(name) + 8, 60) + '"'


def flow_md(ch, cap=MAX_FILES):
    """The file flow diagram as Markdown: the fence (none if no file import
    edge), then the lines of what is not in it."""
    nodes, edges, notes = flow_view(ch, cap)
    out = ([FLOW_KEY, "```mermaid\n" + render_flow(ch, nodes, edges) + "```"] if edges
           else ["No import edges between these files."])
    return "\n\n".join(out + notes) + "\n"


def md_cell(text):
    """Text that is safe in one Markdown table cell."""
    return MD_SPECIAL.sub(r"\\\1", text.replace("\r", " ").replace("\n", " "))


def md_code(text):
    """A Markdown code span for text, safe in a table cell."""
    text = text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")
    tick = "`" * (max(map(len, re.findall("`+", text)), default=0) + 1)
    pad = " " if text[:1] == "`" or text[-1:] == "`" else ""
    return f"{tick}{pad}{text}{pad}{tick}"


def md_file(f):
    """The file cell: `path`, or `old` → `new` for a rename."""
    return md_code(f["path"]) if f["old"] == f["path"] else f"{md_code(f['old'])} \u2192 {md_code(f['path'])}"


def table(ch, cap=MAX_ROWS):
    """A Markdown table of the changed files ('' if none), max cap rows.

    Biggest first (lines changed, descending), then by path, so a cap never
    hides a big file behind many small ones. The "more" row counts the rest.
    """
    rows = sorted(((c, f) for c, files in change.groups(ch) for f in files),
                  key=lambda r: (-size(r[1]), r[1]["path"], r[1]["old"]))
    if not rows:
        return ""
    out = ["| component | file | +/− |", "|---|---|---|"]
    out += [f"| {md_cell(c)} | {md_file(f)} | {change.file_counts(f)} |"
            for c, f in rows[:cap]]
    if len(rows) > cap:
        rest = [f for _, f in rows[cap:]]
        out.append(f"| … | +{len(rest)} more files | {change.sum_lines(rest)} |")
    return "\n".join(out) + "\n"


def diagrams(ch, budget=BUDGET):
    """(component Markdown, file flow Markdown or None). The two diagrams together
    get at most budget chars: if they are larger, the file flow is dropped (None),
    and the ch["reduced"] note says so. Call it before change.summary()."""
    comp = components_md(ch, fit(ch, budget))
    flow = flow_md(ch)
    if len(comp) + len(flow) > budget:
        flow = None
        ch["reduced"] = (ch["reduced"] + ", " if ch["reduced"] else
                         f"reduced to fit {budget:,} chars: ") + "file flow diagram dropped"
    return comp, flow


def dropped(budget):
    return f"Not shown: the two diagrams are larger than {budget:,} chars. The component diagram stays.\n"


def sections(ch, budget=BUDGET, files=True):
    """### Components, ### File flow and (files) ### Files, as Markdown (see diagrams())."""
    comp, flow = diagrams(ch, budget)
    out = ["### Components", "", comp, "### File flow", "", flow or dropped(budget)]
    rows = table(ch) if files else ""
    if rows:
        out += ["### Files", "", rows]
    return "\n".join(out)


def pr_body(ch, budget=BUDGET):
    """The PR/MR block and `vchange diff`: the summary line, ### Architecture with
    the component (C4) diagram, then the file flow in a closed <details>. No file table."""
    comp, flow = diagrams(ch, budget)
    out = [change.summary(ch)[0], "", "### Architecture", "", comp]
    out += (["<details><summary>File flow</summary>", "", flow, "</details>", ""] if flow
            else [dropped(budget)])
    return "\n".join(out)


def markdown(ch, budget=BUDGET, files=False):
    """Summary lines, then sections(): component diagram, file flow, file table (files)."""
    body = sections(ch, budget, files)
    return "\n".join(change.summary(ch)) + "\n\n" + body
