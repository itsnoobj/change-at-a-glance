"""Render the change model as Mermaid flowcharts and a file table (deterministic)."""
import hashlib
import re

import change

BUDGET = 50_000  # chars of Mermaid: Mermaid's default maxTextSize; GitHub bodies max 65,536
MAX_EDGES = 499  # Mermaid's default maxEdges is 500 and it refuses 500
MAX_ROWS = 50  # file rows in the Markdown table under the diagram
EDGE_RE = re.compile(r"^  [cf]_\w+ -(?:-|\.-)>(?:\|[^|\n]*\|)? [cf]_\w+$", re.M)
STYLE = {"added": "fill:#d1fae5,stroke:#059669",
         "removed": "fill:#fee2e2,stroke:#dc2626",
         "changed": "fill:#fef3c7,stroke:#d97706",
         "unchanged": "fill:#f3f4f6,stroke:#9ca3af,color:#6b7280"}
EDGE = {"added": "stroke:#059669,stroke-width:2px",
        "removed": "stroke:#dc2626,stroke-width:2px",
        "changed": "stroke:#d97706,stroke-width:2px"}
MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|~#&])")


def label(text):
    """A quoted Mermaid label that is safe for any text."""
    for a, b in (("#", "#35;"), ('"', "#quot;"), ("<", "#lt;"), (">", "#gt;"),
                 ("`", "#96;"), ("&", "#38;"), ("|", "#124;"), ("\n", "#10;"), ("\r", "#13;")):
        text = text.replace(a, b)
    return f'"{text}"'


def comp_id(name):
    """Stable node ID for a component: a prefix plus a short sha1 (no name text, so no clash)."""
    return "c_" + hashlib.sha1(name.encode()).hexdigest()[:10]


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
    args = (False, None)
    text, notes = render(ch), []
    if not fits(text, budget):
        notes.append("unchanged neighbors hidden")
        args = (True, None)
        text = render(ch, *args)
    if not fits(text, budget):  # last resort: the components with the most changed lines
        nodes = ch["diff"]["nodes"]
        names = sorted((c for c, s in nodes.items() if s != "unchanged"),
                       key=lambda c: (-sum(size(f) for f in ch["components"].get(c, [])), c))
        k = len(names)
        while k > 0 and not fits(text, budget):
            k = k * 3 // 4
            args = (True, set(names[:k]))
            text = render(ch, *args)
        notes.append(f"only the {k} biggest of {len(names)} components")
    ch["reduced"] = f"reduced to fit {budget:,} chars, {MAX_EDGES} edges: " + ", ".join(notes) if notes else ""
    ch["view"] = args
    return text


def not_shown(items):
    """'Not in diagram (no imports): a +1 −0 · b +2 −2' for [(name, files)], or ''."""
    items = [(n, fs) for n, fs in items if fs]
    if not items:
        return ""
    return "Not in diagram (no imports): " + " \u00b7 ".join(
        f"{md_cell(n)} {change.sum_lines(fs)}" for n, fs in items)


def components_md(ch, text):
    """The component diagram as Markdown: the fence (none if it has no edge), then
    the line of the components that are not in it. text: from fit()."""
    _, edges, isolated = view(ch, *ch.get("view", (False, None)))
    out = ["```mermaid\n" + text + "```"] if edges else ["No import edges between these components."]
    note = not_shown((c, ch["components"].get(c, [])) for c in isolated)
    return "\n\n".join(out + ([note] if note else [])) + "\n"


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


def markdown(ch, budget=BUDGET, files=False):
    """Summary lines, then the diagram in a ```mermaid fence; files: then the file table."""
    text = fit(ch, budget)
    out = "\n".join(change.summary(ch)) + "\n\n" + components_md(ch, text)
    rows = table(ch) if files else ""
    return out + ("\n" + rows if rows else "")
