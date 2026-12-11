"""Render the change model as a Mermaid flowchart (deterministic)."""
import hashlib
import re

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
    for a, b in (("#", "#35;"), ('"', "#quot;"), ("<", "#lt;"), (">", "#gt;")):
        text = text.replace(a, b)
    return f'"{text}"'


def comp_id(name):
    """Stable node ID for a component: c_ + sanitized name (+ hash if not 1:1)."""
    safe = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if safe != name:
        safe += "_" + hashlib.sha1(name.encode()).hexdigest()[:6]
    return "c_" + safe


def file_id(path):
    """Stable node ID for a file: f_ + short sha1 of the path."""
    return "f_" + hashlib.sha1(path.encode()).hexdigest()[:10]


def file_label(f):
    name = f["path"] if f["old"] == f["path"] else f"{f['old']} → {f['path']}"
    return f"{name}\u00a0{change.fmt_lines(f)}".replace(" \u2212", "\u00a0\u2212")  # no wrap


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
        files = sorted(comps.get(name, []), key=lambda f: f["path"])
        if not files:
            out.append(f"  {cid}[{label(name)}]")
            continue
        out.append(f"  subgraph {cid}[{label(name)}]")
        out.append("    direction LR")
        for f in files[:MAX_FILES]:
            out.append(f"    {file_id(f['path'])}[{label(file_label(f))}]")
            classes[f["status"]].append(file_id(f["path"]))
        if len(files) > MAX_FILES:
            k = len(files) - MAX_FILES
            out.append(f"    {cid}_more[{label(f'… +{k} more files')}]")
            classes["changed"].append(f"{cid}_more")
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
