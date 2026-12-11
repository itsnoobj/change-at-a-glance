"""Components, import edges, and the diff of two component graphs."""
import ast
import posixpath
import re

ROOT = "(root)"
PY_EXT = (".py",)
JS_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
JS_TRY = (".ts", ".tsx", ".js", ".jsx", ".mjs")
JS_RE = re.compile(r"""\b(?:import|export)\s([^'"`;]*?)\bfrom\s*['"]([^'"\n]+)['"]"""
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


MODEL_RE = re.compile(r"(system|person|external|component|edge)\s+(?![:\s])")
FIELDS = {"system": (2, 2), "person": (2, 3), "external": (2, 4), "component": (5, 5), "edge": (1, 2)}
ID_RE = re.compile(r"[^\s|:#]+")
COMMENT_RE = re.compile(r"^\s*#.*|\s#(?:\s|$).*")  # a line that starts with '#', or ' # text': 'PR #1' stays


def model_line(line):
    """The kind of a C4 model line ('component', 'edge', ...), or None for an old line."""
    m = MODEL_RE.match(line)
    return m.group(1) if m and ("|" in line or "->" in line) else None


def parse_model(text):
    """arch.map -> the model: {"rules": [(component, regex)], "system", "people",
    "externals", "components", "edges", "lines"}.

    Old lines: 'component: glob, glob'. Model lines ('|' between fields):
      system ID | name
      person ID | name [| type]
      external ID | name [| type [| shape]]     (shape: db = a cylinder)
      component ID | name | type | glob, glob | responsibility
      edge A -> B [| label]
    Globs of both kinds go in "rules" in line order (first match wins).
    A comment: a line that starts with '#', or ' # ' to the end of a line ('PR #1' is text).
    Raise ValueError (with the line number) for a bad line.
    """
    m = {"rules": [], "system": None, "people": {}, "externals": {}, "components": {},
         "edges": {}, "lines": []}
    names, ends = set(), []
    for n, raw in enumerate(text.splitlines(), 1):
        line = COMMENT_RE.sub("", raw).strip()
        if not line:
            continue
        m["lines"].append(line)
        kind = model_line(line)
        word = MODEL_RE.match(line)
        if kind is None and word and ":" not in line:  # 'person bob': a model line with no '|'
            kind = word.group(1)
        if kind is None:
            name, sep, globs = line.partition(":")
            if not sep or not name.strip():
                raise ValueError(f"arch.map line {n}: expected 'component: glob, glob'")
            names.add(name.strip())
            m["rules"] += [(name.strip(), glob_re(g)) for g in globs.split(",") if g.strip()]
            continue
        fields = [f.strip() for f in line[len(kind):].split("|")]
        lo, hi = FIELDS[kind]
        if not lo <= len(fields) <= hi:
            raise ValueError(f"arch.map line {n}: '{kind}' needs {lo} to {hi} fields with '|' between them")
        head = fields[0]
        if kind == "edge":
            a, arrow, b = head.partition("->")
            a, b = a.strip(), b.strip()
            if not arrow or not ID_RE.fullmatch(a) or not ID_RE.fullmatch(b):
                raise ValueError(f"arch.map line {n}: expected 'edge A -> B | label'")
            if a == b:
                raise ValueError(f"arch.map line {n}: an edge from '{a}' to itself")
            if (a, b) in m["edges"]:
                raise ValueError(f"arch.map line {n}: edge {a} -> {b} is there twice")
            m["edges"][a, b] = fields[1] if len(fields) > 1 else ""
            ends.append((n, a, b))
            continue
        if not ID_RE.fullmatch(head):
            raise ValueError(f"arch.map line {n}: '{head}' is not an ID (no spaces)")
        if kind == "system":
            if m["system"]:
                raise ValueError(f"arch.map line {n}: a second 'system' line (one only)")
            m["system"] = {"id": head, "name": fields[1]}
            continue
        if any(head in m[k] for k in ("people", "externals", "components")):
            raise ValueError(f"arch.map line {n}: ID '{head}' is used twice")
        fields += [""] * (hi - len(fields))
        if kind == "person":
            m["people"][head] = {"name": fields[1], "type": fields[2] or "Person"}
        elif kind == "external":
            m["externals"][head] = {"name": fields[1], "type": fields[2] or "External", "shape": fields[3]}
        else:
            m["components"][head] = {"name": fields[1], "type": fields[2], "desc": fields[4]}
            m["rules"] += [(head, glob_re(g)) for g in fields[3].split(",") if g.strip()]
    known = names | set(m["people"]) | set(m["externals"]) | set(m["components"])
    for n, a, b in ends:
        for x in (a, b):
            if x not in known:
                raise ValueError(f"arch.map line {n}: edge end '{x}' is not a component, person or external")
    return m


def parse_archmap(text):
    """The glob rules of arch.map: [(component, regex)] (see parse_model())."""
    return parse_model(text)["rules"]


HIDDEN_TYPES = ("tests", "docs")  # component types that are not a box in the C4 diagram


def is_hidden(model, c):
    """A component of type Tests or Docs (the part before ':', any case)."""
    t = model["components"].get(c, {}).get("type", "")
    return t.split(":")[0].strip().lower() in HIDDEN_TYPES


def drift(model, paths, edges, comp):
    """Where the model and the repo do not agree.

    paths: the tracked files; edges: {(a, b): n} component import edges;
    comp: path -> component. Returns {"unmapped": files that no glob of
    arch.map matches, "unlabelled": import edges with no 'edge' line (an
    edge of a Tests or Docs component does not count)}, both sorted.
    """
    unmapped = sorted(p for p in paths if not any(rx.fullmatch(p) for _, rx in model["rules"]))
    unlabelled = sorted(e for e in edges if e not in model["edges"]
                        and not any(is_hidden(model, c) for c in e))
    return {"unmapped": unmapped, "unlabelled": unlabelled}


def stale(model, paths, edges, comp):
    """Model lines that the repo does not use (notes, not drift: a call that is
    not an import, such as HTTP, is a good reason for a model edge).

    Returns {"no_files": components that no file maps to, "no_import": model
    edges between two components (not Tests or Docs) with no import edge}, sorted.
    """
    used = {comp(p) for p in paths}
    comps = model["components"]
    return {"no_files": sorted(c for c in comps if c not in used),
            "no_import": sorted(e for e in model["edges"] if e not in edges
                                and all(c in comps and not is_hidden(model, c) for c in e))}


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

def dotted(node):
    """'a.b.c' for a chain of Name and Attribute nodes, else None."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id] + parts[::-1]) if isinstance(node, ast.Name) else None


def py_imports(text):
    """[(level, module, names, uses)] from Python source; [] if it does not parse.

    uses: ((name, attributes), ...): the attributes the file uses on a bound
    module name (`x.foo`). The name is '' for `import x`, else an imported name.
    """
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    return tree_imports(tree)


def tree_imports(tree):
    """py_imports() of a parsed module."""
    attrs = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute):
            chain = dotted(n.value)
            if chain:
                attrs.setdefault(chain, set()).add(n.attr)
    used = lambda bound: tuple(sorted(attrs.get(bound, ())))
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out += [(0, a.name, (), (("", used(a.asname or a.name)),)) for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            out.append((n.level, n.module or "", tuple(a.name for a in n.names),
                        tuple((a.name, used(a.asname or a.name)) for a in n.names)))
    return out


def strip_js_comments(text):
    """JS/TS source without // and /* */ comments. Strings stay as they are
    (best effort: regex literals are not known)."""
    return JS_TOKEN_RE.sub(lambda m: "" if m.group(0)[:2] == "//" else
                           " " if m.group(0)[:2] == "/*" else m.group(0), text)


def js_names(clause):
    """Imported names of an import/export clause: named ones, 'default', or '*'."""
    clause = re.sub(r"^\s*type\s+(?=[\w{*])", "", clause or "")
    names = []
    head, brace, rest = clause.partition("{")
    for part in head.split(","):  # `D`, `* as ns`, `*`
        if part.strip():
            names.append("*" if part.strip().startswith("*") else "default")
    if not (head.strip() or brace):
        names.append("*")
    for part in rest.split("}", 1)[0].split(","):
        name = re.sub(r"^\s*type\s+", "", part).split(" as ")[0].strip()
        if name:
            names.append(name)
    return tuple(names)


def js_import_names(text):
    """[(specifier, names)] from JS/TS source (relative ones only), comments ignored.

    A side-effect import, import() and require() import '*'. For
    `import * as ns`, the members the file uses (`ns.get`) are the names.
    """
    out, text = [], strip_js_comments(text)
    for m in JS_RE.finditer(text):
        clause, spec = m.group(1), m.group(2) or m.group(3) or m.group(4)
        if spec.startswith("."):
            names = js_names(clause) if m.group(2) else ("*",)
            ns = re.search(r"\*\s*as\s+([\w$]+)", clause or "")
            used = sorted(set(re.findall(r"(?<![\w$.])" + re.escape(ns.group(1))
                                         + r"\s*\.\s*([\w$]+)", text))) if ns else []
            if used:
                names = tuple(n for n in names if n != "*") + tuple(used)
            out.append((spec, names))
    return out


def js_imports(text):
    """Import specifiers from JS/TS source (relative ones only), comments ignored."""
    return [spec for spec, _ in js_import_names(text)]


DOC_MAX = 45  # chars of the purpose line of a file node
JS_DOC_RE = re.compile(r"\A(?:#![^\n]*\n)?\s*((?://[^\n]*\n?\s*)+|/\*.*?\*/)", re.S)
DOC_SKIP = re.compile(r"(?:eslint|prettier|@|tslint|istanbul|jshint|global\b|use strict)")


def doc_line(text):
    """The first non-empty line of text, cut to DOC_MAX chars with '…'."""
    line = next((l.strip() for l in (text or "").splitlines() if l.strip()), "")
    return line if len(line) <= DOC_MAX else line[:DOC_MAX - 1] + "\u2026"


def js_doc(text):
    """The text of the comment at the top of a JS/TS file (lint pragmas left out)."""
    m = JS_DOC_RE.match(text)
    if not m:
        return ""
    lines = [l.strip().lstrip("/*").strip() for l in m.group(1).splitlines()]
    return "\n".join(l.rstrip("*/").strip() for l in lines if l and not DOC_SKIP.match(l))


PY_SKIP = re.compile(r"#!|#.*(?:coding[:=]|noqa|type:|pylint|pragma)")


def py_comment(data):
    """The text of the first comment line at the top of a Python file (no
    shebang, coding or lint line), or ''."""
    for line in data.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line.startswith("#"):
            return ""
        if not PY_SKIP.match(line) and line.lstrip("#").strip():
            return line.lstrip("#").strip()
    return ""


def parse_file(path, data):
    """(imports, purpose line) of one file. The purpose line is the first line
    of the module docstring (Python) or of the top comment (JS/TS), or ''.
    A file with no extension counts only with a python shebang."""
    if path.endswith(JS_EXT):
        text = data.decode("utf-8", "replace")
        return js_import_names(text), doc_line(js_doc(text))
    if not path.endswith(PY_EXT) and not re.match(rb"#![^\n]*python", data):
        return [], ""
    try:
        tree = ast.parse(data.decode("utf-8", "replace"))
    except (SyntaxError, ValueError):
        return [], ""
    return tree_imports(tree), doc_line(ast.get_docstring(tree) or py_comment(data))


def raw_imports(path, data):
    """Imports of one file (see parse_file())."""
    return parse_file(path, data)[0]


# ---------- resolve imports against the file list at one revision ----------

def _py_file(base_dir, parts, files):
    p = posixpath.join(base_dir, *parts) if parts else base_dir
    for cand in (p + ".py", p + "/__init__.py"):
        if cand in files:
            return cand
    return None


def resolve_py(path, imp, files):
    """{repo path: imported names} for one Python import.

    Names: the names of `from x import a, b`, or the module of `import x`.
    For a module (`import x`, or `from p import mod` that is a file), the
    attributes the file uses on it (`x.foo`) are the names, if there are any.

    Absolute imports are tried from the repo root, src/, and the file's own
    folder only. No guess by name suffix: a false edge is worse than none.
    """
    level, module, names = imp[:3]
    uses = dict(imp[3]) if len(imp) > 3 else {}
    mod = module.split(".") if module else []
    if level:
        d = posixpath.dirname(path)
        for _ in range(level - 1):
            d = posixpath.dirname(d)
        roots = [d]
    else:
        roots = ["", "src", posixpath.dirname(path)]  # repo root, src layout, script dir
    whole = set(names) or set(uses.get("", ())) or {"." * level + module}
    for root in roots:
        hits = {}
        for n in names:
            h = _py_file(root, mod + [n], files)
            if h:
                hits.setdefault(h, set()).update(uses.get(n) or (n,))
        if not hits:
            for k in range(len(mod), 0, -1):  # longest module prefix that exists
                h = _py_file(root, mod[:k], files)
                if h:
                    hits = {h: whole}
                    break
        if not hits and level and not mod:  # from . import name (name in __init__)
            h = _py_file(root, [], files)
            hits = {h: whole} if h else {}
        if hits:
            return hits
    return {}


def resolve_js(path, imp, files):
    """{repo path: imported names} for one JS/TS import (spec, names)."""
    spec, names = imp
    p = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
    if p.startswith("../") or p == "..":
        return {}
    for cand in [p] + [p + e for e in JS_TRY] + [p + "/index" + e for e in JS_TRY]:
        if cand in files:
            return {cand: set(names)}
    return {}


def resolve(path, imports, files):
    """{imported repo path: sorted tuple of imported names} of one file."""
    out = {}
    for imp in imports:
        hits = resolve_js(path, imp, files) if path.endswith(JS_EXT) else resolve_py(path, imp, files)
        for t, names in hits.items():
            out.setdefault(t, set()).update(names)
    out.pop(path, None)
    return {t: tuple(sorted(n)) for t, n in out.items()}


def build(tree, read, comp=component, skip_tests=False):
    """Component graph at one revision.

    tree: {path: blob sha}; read(path, sha) -> raw imports (cached by the caller);
    comp: path -> component. Returns {"nodes": set, "edges": {(a, b): n},
    "files": {(file, imported file): imported names}}. n: the file imports
    that make the edge. skip_tests: the imports of a test file (is_test())
    make no component edge (a test next to the code is not architecture).
    """
    files = set(tree)
    nodes = {comp(p) for p in files}
    edges, links = {}, {}
    for p in sorted(files):
        if not supported(p):
            continue
        a = comp(p)
        for t, names in sorted(resolve(p, read(p, tree[p]), files).items()):
            links[p, t] = names
            b = comp(t)
            if a != b and not (skip_tests and is_test(p)):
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


TEST_DIRS = {"tests", "test", "__tests__"}
TEST_NAME = re.compile(r"test_[^/]*\.py|[^/]*_test\.py|[^/]*\.(?:test|spec)\.[^/]+")


def is_test(path):
    """A test file: under tests/, test/ or __tests__/, or named test_*.py,
    *_test.py, *.test.* or *.spec.*."""
    parts = path.split("/")
    return bool(TEST_DIRS & set(parts[:-1]) or TEST_NAME.fullmatch(parts[-1]))


def file_diff(base, head, changed, renames=None, gone=()):
    """Diff two file graphs ({(file, imported file): names}).

    changed: paths of the changed files (head path; base path if removed).
    renames: {old path: new path}: a base edge of a renamed file counts as
    an edge of the new path. Only edges that touch a changed file, and no
    edge of a test file. Returns {(a, b): (status, names)}: names at head
    (at base for a removed edge). Status: added, removed, changed (other
    names), unchanged. gone: the deleted files. A removed edge from a file
    that did not change to a file in gone is still in the source: its
    first name gets 'unresolved: '.
    """
    ren = renames or {}
    old = {(ren.get(a, a), ren.get(b, b)): n for (a, b), n in base.items()}
    out = {}
    for e in sorted(set(old) | set(head)):
        if not set(e) & changed or is_test(e[0]) or is_test(e[1]):
            continue
        nb, nh = old.get(e), head.get(e)
        s = ("added" if nb is None else "removed" if nh is None else
             "changed" if nb != nh else "unchanged")
        names = nb if nh is None else nh
        if s == "changed":  # show what changed on the link: +new −gone
            names = (tuple("+" + n for n in sorted(set(nh) - set(nb)))
                     + tuple("\u2212" + n for n in sorted(set(nb) - set(nh)))) or nh
        if s == "removed" and e[0] not in changed and e[1] in gone:
            names = ("unresolved: " + names[0],) + names[1:]
        out[e] = (s, names)
    return out
