"""C4-style component diagram from the model in arch.map, with the change colors on top.

A box: bold name, [type], one line of responsibility, +N −M if it changed.
Arrows: the import edges of the change, labelled from the model, plus the
model edges to people and externals (imports cannot see them).
"""
import change
import to_mermaid as tm

HIDDEN = ("tests", "docs")  # component types that are a line under the diagram, not a box
STYLE = {"person": "fill:#1e3a5f,stroke:#0b1f33,color:#ffffff",
         "ext": "fill:#6b7280,stroke:#374151,color:#ffffff",
         "added": "fill:#d1fae5,stroke:#059669,stroke-width:3px,color:#111827",
         "removed": "fill:#fee2e2,stroke:#dc2626,stroke-width:2px,stroke-dasharray:5 3,color:#111827",
         "changed": "fill:#fef3c7,stroke:#d97706,stroke-width:3px,color:#111827",
         "unchanged": "fill:#f3f4f6,stroke:#9ca3af,color:#4b5563"}
EDGE = {"added": "stroke:#059669,stroke-width:3px",
        "removed": "stroke:#dc2626,stroke-width:2px",
        "changed": "stroke:#d97706,stroke-width:2px"}
ARROW = {"added": "==>", "removed": "-.->"}
MARK = {"added": "NEW", "removed": "REMOVED"}
KEY = ("Architecture from arch.map. Arrow A → B: A uses B. Yellow = changed · grey = unchanged"
       " neighbour · green = new (thick arrow) · red dashed = removed · +N −M: lines changed.")


def has_model(ch):
    """True if the change has a C4 model (at least one component line in arch.map)."""
    return bool(ch.get("model") and ch["model"]["components"])


def is_hidden(model, c):
    """A Tests or Docs component: a line under the diagram, not a box."""
    t = model["components"].get(c, {}).get("type", "")
    return t.split(":")[0].strip().lower() in HIDDEN


def esc(text):
    """Text for inside a quoted Mermaid label (HTML tags are added around it)."""
    return tm.label(text)[1:-1]


def view(ch, hide_grey=False, keep=None):
    """(nodes {component: status}, edges [(a, b, status, label)], actors {id: kind}).

    nodes: the components of the change diff, without Tests/Docs types. An
    unchanged one stays only with an import edge in the diagram. edges: the
    import edges between nodes, and the model edges between a node and a
    person or external (status of the node: added, removed, else unchanged).
    Order: the model's edge lines, then the other edges sorted.
    """
    model = ch["model"]
    nodes = {c: s for c, s in ch["diff"]["nodes"].items() if not is_hidden(model, c)}
    if hide_grey:
        nodes = {c: s for c, s in nodes.items() if s != "unchanged"}
    if keep is not None:
        nodes = {c: s for c, s in nodes.items() if c in keep}
    imports = {e: s for e, s in ch["diff"]["edges"].items() if e[0] in nodes and e[1] in nodes}
    linked = {c for e in imports for c in e}
    nodes = {c: s for c, s in nodes.items() if s != "unchanged" or c in linked}
    actors = dict.fromkeys(model["people"], "person")
    actors.update(dict.fromkeys(model["externals"], "ext"))
    found = dict(imports)
    for (a, b) in model["edges"]:
        end = b if a in actors else a if b in actors else None
        if end in nodes and (a in actors) != (b in actors):
            found[a, b] = nodes[end] if nodes[end] in ("added", "removed") else "unchanged"
    order = {e: i for i, e in enumerate(model["edges"])}
    keys = sorted(found, key=lambda e: (order.get(e, len(order)), e))
    counts = ch["diff"].get("counts", {})
    edges = []
    for a, b in keys:
        s = found[a, b]
        text = model["edges"].get((a, b)) or count_text(s, counts.get((a, b)))
        if s in MARK:
            text = f"{MARK[s]}: {text}" if text else MARK[s]
        edges.append((a, b, s, text))
    used = {x for a, b, _, _ in edges for x in (a, b) if x in actors}
    return nodes, edges, {x: k for x, k in actors.items() if x in used}


def count_text(status, counts):
    """'N import(s)' for an import edge with no label in the model."""
    if not counts:
        return ""
    n = counts[0] if status == "removed" else counts[1]
    return f"{n} import{'' if n == 1 else 's'}"


def box(ch, c, status):
    """The label of a component box."""
    m = ch["model"]["components"].get(c, {"name": c, "type": "Component", "desc": ""})
    head, sep, rest = m["name"].partition(" · ")
    text = f"<b>{esc(head)}</b>{esc(sep + rest)}"
    if status in MARK:
        text += " · " + MARK[status]
    text += f"<br/><small>[{esc(m['type'] or 'Component')}]</small>"
    if m["desc"]:
        text += "<br/>" + esc(m["desc"])
    files = ch["components"].get(c, [])
    if files:
        text += f"<br/><b>{change.sum_lines(files)}</b>"
    return f'"{text}"'


def actor(model, x, kind):
    """The node line text of a person or external (no indent)."""
    m = (model["people"] if kind == "person" else model["externals"])[x]
    text = f'"<b>{esc(m["name"])}</b><br/><small>[{esc(m["type"])}]</small>"'
    nid = tm.node_id("p_" if kind == "person" else "x_", x)
    if kind == "person":
        return f"{nid}([{text}])"
    return f"{nid}[({text})]" if m.get("shape") == "db" else f"{nid}[{text}]"


def nid(model, x):
    if x in model["people"]:
        return tm.node_id("p_", x)
    if x in model["externals"]:
        return tm.node_id("x_", x)
    return tm.comp_id(x)


def render(ch, hide_grey=False, keep=None):
    """Mermaid text (no fence) of the C4-style diagram (see view())."""
    model = ch["model"]
    nodes, edges, actors = view(ch, hide_grey, keep)
    out = ["flowchart TD"] + [f"  classDef {k} {v}" for k, v in STYLE.items()]
    classes = {k: [] for k in STYLE}
    for x, kind in actors.items():
        if kind == "person":
            out.append("  " + actor(model, x, kind))
            classes[kind].append(nid(model, x))
    order = list(model["components"])
    comps = sorted(nodes, key=lambda c: (order.index(c) if c in order else len(order), c))
    sys_ = model.get("system")
    pad = "  "
    if sys_ and comps:
        out.append(f'  subgraph {tm.node_id("s_", sys_["id"])}["{esc(sys_["name"])} · [Software System]"]')
        pad = "    "
    for c in comps:
        out.append(f"{pad}{tm.comp_id(c)}[{box(ch, c, nodes[c])}]")
        classes[nodes[c]].append(tm.comp_id(c))
    if pad != "  ":
        out.append("  end")
    for x, kind in actors.items():
        if kind == "ext":
            out.append("  " + actor(model, x, kind))
            classes[kind].append(nid(model, x))
    styles = {k: [] for k in EDGE}
    for i, (a, b, s, text) in enumerate(edges):
        lab = f"|{tm.label(text)}|" if text else ""
        out.append(f"  {nid(model, a)} {ARROW.get(s, '-->')}{lab} {nid(model, b)}")
        if s in EDGE:
            styles[s].append(str(i))
    out += [f"  linkStyle {','.join(ix)} {EDGE[k]}" for k, ix in styles.items() if ix]
    out += [f"  class {','.join(ids)} {k}" for k, ids in classes.items() if ids]
    return "\n".join(out) + "\n"


def markdown(ch, text):
    """The C4 diagram as Markdown: key, fence (none if no box), then the line of
    the Tests/Docs components. text: from to_mermaid.fit()."""
    model = ch["model"]
    nodes, _, _ = view(ch, *ch.get("view", (False, None)))
    out = [KEY, "```mermaid\n" + text + "```"] if nodes else ["No changed component in the architecture model."]
    hidden = [(model["components"][c]["name"], ch["components"].get(c, []))
              for c in model["components"] if is_hidden(model, c)]
    note = tm.not_shown(hidden, why="tests, docs")
    return "\n\n".join(out + ([note] if note else [])) + "\n"
