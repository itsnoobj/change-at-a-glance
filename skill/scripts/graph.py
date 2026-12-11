"""Components, import edges, and the diff of two component graphs."""
import ast
import posixpath
import re

ROOT = "(root)"
PY_EXT = (".py",)
JS_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
JS_TRY = (".ts", ".tsx", ".js", ".jsx", ".mjs")
JS_RE = re.compile(r"""\b(?:import|export)\s[^'"`;]*?\bfrom\s*['"]([^'"\n]+)['"]"""
                   r"""|\bimport\s*\(?\s*['"]([^'"\n]+)['"]"""
                   r"""|\brequire\s*\(\s*['"]([^'"\n]+)['"]\s*\)""")


def component(path):
    """Default component of a path: its first folder, or (root) for root files."""
    return path.split("/", 1)[0] if "/" in path else ROOT


def supported(path):
    return path.endswith(PY_EXT + JS_EXT)


# ---------- raw imports of one file (cached per blob by the caller) ----------

def py_imports(text):
    """[(level, module, names)] from Python source; [] if it does not parse."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out += [(0, a.name, ()) for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            out.append((n.level, n.module or "", tuple(a.name for a in n.names)))
    return out


def js_imports(text):
    """Import specifiers from JS/TS source (relative ones only)."""
    out = []
    for m in JS_RE.finditer(text):
        spec = next(g for g in m.groups() if g)
        if spec.startswith("."):
            out.append(spec)
    return out


def raw_imports(path, data):
    text = data.decode("utf-8", "replace")
    return py_imports(text) if path.endswith(PY_EXT) else js_imports(text)


# ---------- resolve imports against the file list at one revision ----------

def _py_file(base_dir, parts, files):
    p = posixpath.join(base_dir, *parts) if parts else base_dir
    for cand in (p + ".py", p + "/__init__.py"):
        if cand in files:
            return cand
    return None


def resolve_py(path, imp, files):
    """Repo paths that one Python import refers to."""
    level, module, names = imp
    mod = module.split(".") if module else []
    if level:
        d = posixpath.dirname(path)
        for _ in range(level - 1):
            d = posixpath.dirname(d)
        roots = [d]
    else:
        roots = ["", "src", posixpath.dirname(path)]  # repo root, src layout, script dir
    out = []
    for root in roots:
        hits = [h for h in (_py_file(root, mod + [n], files) for n in names) if h]
        if not hits:
            for k in range(len(mod), 0, -1):  # longest module prefix that exists
                h = _py_file(root, mod[:k], files)
                if h:
                    hits = [h]
                    break
        if not hits and level and not mod:  # from . import name (name in __init__)
            h = _py_file(root, [], files)
            hits = [h] if h else []
        if hits:
            out += hits
            break
    return out


def resolve_js(path, spec, files):
    p = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
    if p.startswith("../") or p == "..":
        return []
    for cand in [p] + [p + e for e in JS_TRY] + [p + "/index" + e for e in JS_TRY]:
        if cand in files:
            return [cand]
    return []


def resolve(path, imports, files):
    fn = resolve_py if path.endswith(PY_EXT) else resolve_js
    out = set()
    for imp in imports:
        out.update(fn(path, imp, files))
    out.discard(path)
    return out


def build(tree, read, comp=component):
    """Component graph at one revision.

    tree: {path: blob sha}; read(path, sha) -> raw imports (cached by the caller);
    comp: path -> component. Returns {"nodes": set, "edges": set of (a, b)}.
    """
    files = set(tree)
    nodes = {comp(p) for p in files}
    edges = set()
    for p in sorted(files):
        if not supported(p):
            continue
        a = comp(p)
        for t in resolve(p, read(p, tree[p]), files):
            b = comp(t)
            if a != b:
                edges.add((a, b))
    return {"nodes": nodes, "edges": edges}


def diff(base, head, changed):
    """Diff two graphs. changed: components that hold changed files.

    Returns {"nodes": {component: status}, "edges": {(a, b): status}} with only
    what the diagram shows. Status: added, removed, changed, unchanged.
    An untouched component is shown only if it has an edge to a touched one
    or an edge that changed.
    """
    status = {}
    for c in base["nodes"] | head["nodes"] | set(changed):
        if c not in base["nodes"] and c in head["nodes"]:
            status[c] = "added"
        elif c in base["nodes"] and c not in head["nodes"]:
            status[c] = "removed"
        else:
            status[c] = "changed" if c in changed else "unchanged"
    touched = {c for c, s in status.items() if s != "unchanged"}
    edges = {}
    for e in base["edges"] | head["edges"]:
        s = ("added" if e not in base["edges"] else
             "removed" if e not in head["edges"] else "unchanged")
        if s != "unchanged" or touched & set(e):
            edges[e] = s
    shown = touched | {c for e in edges for c in e}
    return {"nodes": {c: status[c] for c in shown}, "edges": edges}
