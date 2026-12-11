"""Render the change model as a Mermaid flowchart (deterministic)."""
import hashlib

import change

MAX_FILES = 8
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


def render(ch):
    """Mermaid text (no fence) for a change model."""
    out = ["flowchart LR"]
    out += [f"  classDef {k} {v}" for k, v in STYLE.items()]
    comps, nodes = ch["components"], ch["diff"]["nodes"]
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
        out.append(f"  subgraph {cid}[{label(name)}]")
        out.append("    direction LR")
        for f in files[:MAX_FILES]:
            out.append(f"    {file_id(f['path'])}[{label(file_label(f))}]")
            classes[f["status"]].append(file_id(f["path"]))
        if len(files) > MAX_FILES:
            rest = files[MAX_FILES:]
            out.append(f"    {more_id(name)}[{label(f'… +{len(rest)} more files' + nbsp_lines(rest))}]")
            classes[same_status(rest)].append(more_id(name))
        out.append("  end")
    styles = []
    for i, (a, b) in enumerate(sorted(ch["diff"]["edges"])):
        s = ch["diff"]["edges"][(a, b)]
        out.append(f"  {comp_id(a)} {'-.->' if s == 'removed' else '-->'} {comp_id(b)}")
        if s in EDGE:
            styles.append(f"  linkStyle {i} {EDGE[s]}")
    out += styles
    out += [f"  class {','.join(ids)} {k}" for k, ids in classes.items() if ids]
    return "\n".join(out) + "\n"


def markdown(ch):
    """Summary lines, then the diagram in a ```mermaid fence."""
    return "\n".join(change.summary(ch)) + "\n\n```mermaid\n" + render(ch) + "```\n"
