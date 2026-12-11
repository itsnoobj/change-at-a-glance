"""Components, import edges, and the diff of two component graphs."""
import ast
import posixpath
import re
import sys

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


def glob_re(pat):
    """Glob -> regex. '**' crosses folders, '*' and '?' do not, 'dir/' = 'dir/**'.

    A pattern with no glob characters matches the path itself and all paths under it.
    """
    pat = pat.strip().strip("/") + ("/**" if pat.strip().endswith("/") else "")
    if not re.search(r"[*?\[]", pat):
        return re.compile(re.escape(pat) + r"(?:/.*)?")
    out, i = "", 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pat.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pat[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pat[i] == "?":
            out, i = out + "[^/]", i + 1
        elif pat[i] == "[" and "]" in pat[i + 2:]:
            j = pat.index("]", i + 2)
            body = pat[i + 1:j]
            out += "[" + ("^" + body[1:] if body[:1] == "!" else body) + "]"
            i = j + 1
        else:
            out, i = out + re.escape(pat[i]), i + 1
    return re.compile(out)


def parse_archmap(text):
    """'component: glob, glob' lines (# comments) -> [(component, regex)].

    Raise ValueError for a line that has no 'name:' part.
    """
    rules = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        name, sep, globs = line.partition(":")
        if not sep or not name.strip():
            raise ValueError(f"arch.map line {n}: expected 'component: glob, glob'")
        rules += [(name.strip(), glob_re(g)) for g in globs.split(",") if g.strip()]
    return rules


def mapper(rules):
    """path -> component: the first matching rule, else the top folder."""
    def comp(path):
        for name, rx in rules:
            if rx.fullmatch(path):
                return name
        return component(path)
    return comp


def supported(path):
    """Python or JS/TS by extension, or a file with no extension (maybe a script)."""
    return path.endswith(PY_EXT + JS_EXT) or "." not in posixpath.basename(path)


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
    """Imports of one file. A file with no extension counts only with a python shebang."""
    if path.endswith(JS_EXT):
        return js_imports(data.decode("utf-8", "replace"))
    if not path.endswith(PY_EXT) and not re.match(rb"#![^\n]*python", data):
        return []
    return py_imports(data.decode("utf-8", "replace"))


# ---------- resolve imports against the file list at one revision ----------

def _py_file(base_dir, parts, files):
    p = posixpath.join(base_dir, *parts) if parts else base_dir
    for cand in (p + ".py", p + "/__init__.py"):
        if cand in files:
            return cand
    return None


def py_index(files):
    """{last module name: [module path without .py or /__init__.py]} for .py files."""
    idx = {}
    for f in files:
        if f.endswith("/__init__.py"):
            m = f[:-12]
        elif f.endswith(".py"):
            m = f[:-3]
        else:
            continue
        idx.setdefault(m.rsplit("/", 1)[-1], []).append(m)
    return idx


STDLIB = set(getattr(sys, "stdlib_module_names", ()))


def _unique_suffix(mod, files, idx):
    """The one repo file whose module path ends with mod (for sys.path tricks)."""
    if idx is None or not mod or mod[0] in STDLIB:
        return None
    tail = "/".join(mod)
    hits = [m for m in idx.get(mod[-1], ()) if m == tail or m.endswith("/" + tail)]
    return _py_file(hits[0], [], files) if len(hits) == 1 else None


def resolve_py(path, imp, files, idx=None):
    """Repo paths that one Python import refers to.

    Absolute imports are tried from the repo root, src/, and the file's own
    folder; then as the unique repo module with that path suffix.
    """
    level, module, names = imp
    mod = module.split(".") if module else []
    if level:
        d = posixpath.dirname(path)
        for _ in range(level - 1):
            d = posixpath.dirname(d)
        roots = [d]
    else:
        roots = ["", "src", posixpath.dirname(path)]  # repo root, src layout, script dir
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
            return hits
    if not level:
        for k in range(len(mod), 0, -1):
            for parts in ([mod + [n] for n in names] if k == len(mod) else []) + [mod[:k]]:
                h = _unique_suffix(parts, files, idx)
                if h:
                    return [h]
    return []


def resolve_js(path, spec, files):
    p = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
    if p.startswith("../") or p == "..":
        return []
    for cand in [p] + [p + e for e in JS_TRY] + [p + "/index" + e for e in JS_TRY]:
        if cand in files:
            return [cand]
    return []


def resolve(path, imports, files, idx=None):
    out = set()
    for imp in imports:
        if path.endswith(JS_EXT):
            out.update(resolve_js(path, imp, files))
        else:
            out.update(resolve_py(path, imp, files, idx))
    out.discard(path)
    return out


def build(tree, read, comp=component):
    """Component graph at one revision.

    tree: {path: blob sha}; read(path, sha) -> raw imports (cached by the caller);
    comp: path -> component. Returns {"nodes": set, "edges": set of (a, b)}.
    """
    files = set(tree)
    nodes = {comp(p) for p in files}
    edges, idx = set(), py_index(files)
    for p in sorted(files):
        if not supported(p):
            continue
        a = comp(p)
        for t in resolve(p, read(p, tree[p]), files, idx):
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
