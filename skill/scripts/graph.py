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

JS_TOKEN_RE = re.compile(r"""'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\])*`"""
                         r"""|//[^\n]*|/\*.*?(?:\*/|\Z)""", re.S)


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


def strip_js_comments(text):
    """JS/TS source without // and /* */ comments. Strings stay as they are
    (best effort: regex literals are not known)."""
    return JS_TOKEN_RE.sub(lambda m: "" if m.group(0)[:2] == "//" else
                           " " if m.group(0)[:2] == "/*" else m.group(0), text)


def js_imports(text):
    """Import specifiers from JS/TS source (relative ones only), comments ignored."""
    out = []
    for m in JS_RE.finditer(strip_js_comments(text)):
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


def resolve_py(path, imp, files):
    """Repo paths that one Python import refers to.

    Absolute imports are tried from the repo root, src/, and the file's own
    folder only. No guess by name suffix: a false edge is worse than none.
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
    return []


def resolve_js(path, spec, files):
    p = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
    if p.startswith("../") or p == "..":
        return []
    for cand in [p] + [p + e for e in JS_TRY] + [p + "/index" + e for e in JS_TRY]:
        if cand in files:
            return [cand]
    return []


def resolve(path, imports, files):
    out = set()
    for imp in imports:
        if path.endswith(JS_EXT):
            out.update(resolve_js(path, imp, files))
        else:
            out.update(resolve_py(path, imp, files))
    out.discard(path)
    return out


def build(tree, read, comp=component):
    """Component graph at one revision.

    tree: {path: blob sha}; read(path, sha) -> raw imports (cached by the caller);
    comp: path -> component. Returns {"nodes": set, "edges": {(a, b): n},
    "files": set of (file, imported file)}. n: the file imports that make the edge.
    """
    files = set(tree)
    nodes = {comp(p) for p in files}
    edges, links = {}, set()
    for p in sorted(files):
        if not supported(p):
            continue
        a = comp(p)
        for t in sorted(resolve(p, read(p, tree[p]), files)):
            links.add((p, t))
            b = comp(t)
            if a != b:
                edges[a, b] = edges.get((a, b), 0) + 1
    return {"nodes": nodes, "edges": edges, "files": links}


def diff(base, head, changed):
    """Diff two graphs. changed: components that hold changed files.

    Returns {"nodes": {component: status}, "edges": {(a, b): status},
    "counts": {(a, b): (n at base, n at head)}} with only what the diagram
    shows. Status: added, removed, changed, unchanged. An edge is changed if
    its count of file imports changed. An untouched component is shown only
    if it has an edge to a touched one or an edge that changed.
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
    edges, counts = {}, {}
    for e in set(base["edges"]) | set(head["edges"]):
        nb, nh = base["edges"].get(e, 0), head["edges"].get(e, 0)
        s = ("added" if not nb else "removed" if not nh else
             "changed" if nb != nh else "unchanged")
        if s != "unchanged" or touched & set(e):
            edges[e], counts[e] = s, (nb, nh)
    shown = touched | {c for e in edges for c in e}
    return {"nodes": {c: status[c] for c in shown}, "edges": edges, "counts": counts}
