"""Render the change model as a Mermaid flowchart (deterministic)."""
import hashlib
import re

import change

MAX_FILES = 8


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
    return f"{name} {change.fmt_lines(f)}"


def render(ch):
    """Mermaid text (no fence) for a change model."""
    out = ["flowchart LR"]
    comps = ch["components"]
    if not comps:
        out.append(f"  empty[{label('no changes')}]")
    for name in sorted(comps):
        cid = comp_id(name)
        out.append(f"  subgraph {cid}[{label(name)}]")
        files = sorted(comps[name], key=lambda f: f["path"])
        for f in files[:MAX_FILES]:
            out.append(f"    {file_id(f['path'])}[{label(file_label(f))}]")
        if len(files) > MAX_FILES:
            k = len(files) - MAX_FILES
            out.append(f"    {cid}_more[{label(f'… +{k} more files')}]")
        out.append("  end")
    touched = set(comps)
    edges = sorted(e for e in ch.get("head", {}).get("edges", ()) if touched & set(e))
    for name in sorted({c for e in edges for c in e} - touched):
        out.append(f"  {comp_id(name)}[{label(name)}]")
    for a, b in edges:
        out.append(f"  {comp_id(a)} --> {comp_id(b)}")
    return "\n".join(out) + "\n"


def markdown(ch):
    """Summary lines, then the diagram in a ```mermaid fence."""
    return "\n".join(change.summary(ch)) + "\n\n```mermaid\n" + render(ch) + "```\n"
