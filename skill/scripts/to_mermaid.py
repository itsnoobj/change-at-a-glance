"""Render the change model as a Mermaid flowchart (deterministic)."""
import hashlib
import re

import change

MAX_FILES = 8
SMALL_CAP = 3
BUDGET = 50_000  # chars of Mermaid: Mermaid's default maxTextSize; GitHub bodies max 65,536
MAX_EDGES = 499  # Mermaid's default maxEdges is 500 and it refuses 500
EDGE_RE = re.compile(r"^  c_\w+ -(?:-|\.-)> c_\w+$", re.M)
STYLE = {"added": "fill:#d1fae5,stroke:#059669",
         "removed": "fill:#fee2e2,stroke:#dc2626",
         "changed": "fill:#fef3c7,stroke:#d97706",
         "unchanged": "fill:#f3f4f6,stroke:#9ca3af,color:#6b7280"}
EDGE = {"added": "stroke:#059669,stroke-width:2px",
        "removed": "stroke:#dc2626,stroke-width:2px"}


def label(text):
    """A quoted Mermaid label that is safe for any text."""
    for a, b in (("#", "#35;"), ('"', "#quot;"), ("<", "#lt;"), (">", "#gt;"),
                 ("`", "#96;"), ("&", "#38;"), ("\n", "#10;"), ("\r", "#13;")):
        text = text.replace(a, b)
    return f'"{text}"'


def _hid(prefix, text):
    """Node ID: a prefix plus a short sha1. No name text, so IDs never clash."""
    return prefix + hashlib.sha1(text.encode()).hexdigest()[:10]


def comp_id(name):
    """Stable node ID for a component."""
    return _hid("c_", name)


def file_id(path):
    """Stable node ID for a file."""
    return _hid("f_", path)


def more_id(name):
    """Stable node ID for the '+K more files' node of a component."""
    return _hid("m_", name)


def file_label(f):
    name = f["path"] if f["old"] == f["path"] else f"{f['old']} → {f['path']}"
    if f.get("submodule"):
        shas = "→".join(x[:7] for x in f["submodule"] if x)
        return f"{name}\u00a0submodule\u00a0{shas}"
    return f"{name}\u00a0{change.fmt_lines(f)}".replace(" \u2212", "\u00a0\u2212")  # no wrap


def size(f):
    """Lines changed in a file (0 for binary)."""
    return (f["added"] or 0) + (f["deleted"] or 0)


def nbsp_lines(files):
    """'\u00a0+A\u00a0\u2212D' summed over files."""
    a, d = sum(f["added"] or 0 for f in files), sum(f["deleted"] or 0 for f in files)
    return f"\u00a0+{a}\u00a0\u2212{d}"


def same_status(files):
    """The status all files share, else 'changed'."""
    st = {f["status"] for f in files}
    return st.pop() if len(st) == 1 else "changed"


def render(ch, cap=MAX_FILES, collapse=False, hide_grey=False, keep=None):
    """Mermaid text (no fence) for a change model.

    cap: files shown per component; collapse: one node per component instead
    of its files; hide_grey: drop unchanged neighbors; keep: only these components.
    """
    out = ["flowchart LR"]
    out += [f"  classDef {k} {v}" for k, v in STYLE.items()]
    comps, nodes = ch["components"], dict(ch["diff"]["nodes"])
    if hide_grey:
        nodes = {c: s for c, s in nodes.items() if s != "unchanged"}
    if keep is not None:
        nodes = {c: s for c, s in nodes.items() if c in keep}
    classes = {k: [] for k in STYLE}
    if not nodes:
        out.append(f"  empty[{label('no changes')}]")
    for name in sorted(nodes):
        cid = comp_id(name)
        classes[nodes[name]].append(cid)
        files = sorted(comps.get(name, []), key=lambda f: (-size(f), f["path"]))
        if not files:
            out.append(f"  {cid}[{label(name)}]")
            continue
        if collapse:
            out.append(f"  {cid}[{label(f'{name} · {len(files)} files' + nbsp_lines(files))}]")
            continue
        out.append(f"  subgraph {cid}[{label(name)}]")
        out.append("    direction LR")
        for f in files[:cap]:
            out.append(f"    {file_id(f['path'])}[{label(file_label(f))}]")
            classes[f["status"]].append(file_id(f["path"]))
        if len(files) > cap:
            rest = files[cap:]
            out.append(f"    {more_id(name)}[{label(f'… +{len(rest)} more files' + nbsp_lines(rest))}]")
            classes[same_status(rest)].append(more_id(name))
        out.append("  end")
    styles = {k: [] for k in EDGE}
    edges = [e for e in sorted(ch["diff"]["edges"]) if e[0] in nodes and e[1] in nodes]
    for i, (a, b) in enumerate(edges):
        s = ch["diff"]["edges"][(a, b)]
        out.append(f"  {comp_id(a)} {'-.->' if s == 'removed' else '-->'} {comp_id(b)}")
        if s in EDGE:
            styles[s].append(str(i))
    out += [f"  linkStyle {','.join(ix)} {EDGE[k]}" for k, ix in styles.items() if ix]
    out += [f"  class {','.join(ids)} {k}" for k, ids in classes.items() if ids]
    return "\n".join(out) + "\n"


def fits(text, budget):
    return len(text) <= budget and len(EDGE_RE.findall(text)) <= MAX_EDGES


def fit(ch, budget=BUDGET):
    """Mermaid text of at most budget chars and MAX_EDGES edges.

    Reduce detail in steps until it fits.
    Sets ch["reduced"] to a note for the summary line ("" if nothing was reduced).
    """
    steps = [({}, None),
             ({"cap": SMALL_CAP}, f"max {SMALL_CAP} files per component"),
             ({"collapse": True}, "files collapsed to one node per component"),
             ({"collapse": True, "hide_grey": True}, "unchanged neighbors hidden")]
    notes = []
    for kw, note in steps:
        if note:
            notes.append(note)
        text = render(ch, **kw)
        if fits(text, budget):
            break
    else:  # last resort: the components with the most changed lines
        nodes = ch["diff"]["nodes"]
        names = sorted((c for c, s in nodes.items() if s != "unchanged"),
                       key=lambda c: (-sum(size(f) for f in ch["components"].get(c, [])), c))
        k = len(names)
        while k > 0 and not fits(text, budget):
            k = k * 3 // 4
            text = render(ch, **kw, keep=set(names[:k]))
        notes.append(f"only the {k} biggest of {len(names)} components")
    ch["reduced"] = f"reduced to fit {budget:,} chars, {MAX_EDGES} edges: " + ", ".join(notes) if notes else ""
    return text


def markdown(ch, budget=BUDGET):
    """Summary lines, then the diagram in a ```mermaid fence."""
    text = fit(ch, budget)
    return "\n".join(change.summary(ch)) + "\n\n```mermaid\n" + text + "```\n"
