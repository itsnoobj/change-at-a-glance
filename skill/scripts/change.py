"""Collect one change (base..head) into a plain dict for the renderers."""
import os
import re

import gitio
import graph

ARCH_MAP = "arch.map"
TICKETS_MD = "tickets.md"
TICKET_RE = re.compile(r"\b[EST]\d+(?:\.\d+){0,2}\b")  # E1, S1.2, T1.2.3
DOTTED_RE = re.compile(r"\b[EST]\d+(?:\.\d+){1,2}\b")  # S1.2, T1.2.3 (not S3, E2, T4)


def ticket_ids(*texts, known=None):
    """Unique ticket IDs in the texts, sorted naturally.

    known: the IDs in tickets.md; only these count. Without it, an ID must
    have a dot, because S3, E2, T4 are common words.
    """
    rx = TICKET_RE if known is not None else DOTTED_RE
    ids = {m.group(0) for t in texts for m in rx.finditer(t or "")}
    if known is not None:
        ids &= known
    return sorted(ids, key=lambda i: (i[0], [int(n) for n in i[1:].split(".")]))


def known_ids(rev, cwd=None):
    """The ticket IDs in tickets.md at rev, or None if rev has no tickets.md."""
    md = gitio.show(rev, TICKETS_MD, cwd)
    return {m.group(0) for m in TICKET_RE.finditer(md)} if md is not None else None


def lead_id(subject, known=None):
    """The ticket ID at the start of a commit subject, or None.

    The same filter as ticket_ids: with known, only those IDs count.
    """
    m = TICKET_RE.match(subject.lstrip())
    return m.group(0) if m and ticket_ids(m.group(0), known=known) else None


def lead_title(subject, tid=None):
    """'<ID> <subject without the ID>', or the subject if tid is None."""
    subject = " ".join(subject.split())
    if tid is None:
        return subject
    rest = subject[len(tid):].lstrip(" :-\u2014")
    return f"{tid} {rest}".rstrip()


def load_model(cwd=None, rev=None):
    """The model of arch.map (graph.parse_model; an empty model if there is no arch.map).

    rev None, or the commit that is checked out: the arch.map of the work tree
    (an edit shows before it is committed). Another rev: its own arch.map, so
    `vchange pr N` from another branch and each history section use the model
    of their head. If the arch.map of rev has no model ('component' lines) or
    does not parse: the work tree (an old commit is shown in today's model).
    """
    if rev is not None and gitio.sha(rev, cwd) != gitio.sha("HEAD", cwd):
        try:
            m = graph.parse_model(gitio.show(rev, ARCH_MAP, cwd) or "")
        except ValueError:
            m = None
        if m and m["components"]:
            return m
    path = os.path.join(gitio.toplevel(cwd), ARCH_MAP)
    if not os.path.isfile(path):
        return graph.parse_model("")
    with open(path, encoding="utf-8") as f:
        return graph.parse_model(f.read())


class Cache:
    """Trees and graphs by commit, raw imports by blob sha, one `git cat-file` process.

    One Cache can serve many collect() calls (vchange history): each commit's
    graph is parsed once, each blob once. Use it as a context manager.
    """

    def __init__(self, cwd=None):
        self.cwd, self.trees, self.graphs, self.imports, self.blobs = cwd, {}, {}, {}, None
        self.docs = {}  # blob sha -> purpose line, from the same parse as the imports

    def tree(self, rev, kind="blob"):
        if (rev, kind) not in self.trees:
            self.trees[rev, kind] = gitio.ls_tree(rev, self.cwd, kind)
        return self.trees[rev, kind]

    def read(self, path, sha):
        if sha not in self.imports:
            self.imports[sha], self.docs[sha] = graph.parse_file(path, self.blobs.read(sha) or b"")
        return self.imports[sha]

    def doc(self, path, revs):
        """The purpose line of path at the first rev that has it ('' if not parsed)."""
        for rev in revs:
            sha = self.tree(rev).get(path)
            if sha:
                return self.docs.get(sha, "")
        return ""

    def graph(self, rev, comp, key=None, skip_tests=False):
        """The graph of rev with comp (graph.build). key: what makes comp (the
        glob rules); a graph is cached per (rev, key, skip_tests), so two models
        never share one."""
        k = (rev, key, skip_tests)
        if k not in self.graphs:
            if self.blobs is None:
                self.blobs = gitio.BlobReader(self.cwd)
            self.graphs[k] = graph.build(self.tree(rev), self.read, comp, skip_tests)
        return self.graphs[k]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.blobs is not None:
            self.blobs.close()
            self.blobs = None


def collect(spec, cwd=None, branch=None, label=None, cache=None):
    """Build the change model for a range spec like 'main...HEAD'.

    branch: the head branch name, if known (else it is read from git).
    label: the range text to show (default: spec).
    cache: a Cache to share between calls (default: a new one for this call).
    """
    if cache is None:
        with Cache(cwd) as c:
            return collect(spec, cwd, branch, label, c)
    base, head, three = gitio.parse_range(spec)
    base_rev = gitio.base_commit(base, head, three, cwd)
    files = gitio.numstat(base, head, three, cwd)
    model = load_model(cwd, head)
    comp = graph.mapper(model["rules"])
    key = tuple((n, rx.pattern) for n, rx in model["rules"])
    trees = subs = {"base": {}, "head": {}}
    if files:  # an empty change needs no parse of the whole repo
        revs = {"base": base_rev, "head": head}
        trees = {k: cache.tree(r) for k, r in revs.items()}
        subs = {k: cache.tree(r, "commit") for k, r in revs.items()}
        graphs = {k: cache.graph(r, comp, key, bool(model["components"])) for k, r in revs.items()}
    else:
        graphs = {k: {"nodes": set(), "edges": {}, "files": {}} for k in ("base", "head")}
    comps, changed = {}, set()
    for f in files:
        f["component"] = comp(f["path"])
        old, new = subs["base"].get(f["old"]), subs["head"].get(f["path"])
        if old or new:  # a submodule: its commit changed, line counts mean nothing
            f.update(submodule=(old, new), added=0, deleted=0)
        f["status"] = ("added" if f["old"] not in trees["base"] and not old else
                       "removed" if f["path"] not in trees["head"] and not new else "changed")
        comps.setdefault(f["component"], []).append(f)
        changed |= {f["component"], comp(f["old"])}
    flow = graph.file_diff(graphs["base"]["files"], graphs["head"]["files"],
                           {f["path"] for f in files}, {f["old"]: f["path"] for f in files if f["old"] != f["path"]},
                           {f["path"] for f in files if f["status"] == "removed"})
    drift = None
    if model["components"]:  # an empty change has no graph: only the unmapped files
        drift = graph.drift(model, list(trees["head"] or cache.tree(head)), graphs["head"]["edges"], comp)
    known = known_ids(head, cwd)
    tickets = ticket_ids(branch if branch is not None else gitio.branch_name(head, cwd),
                         gitio.messages(base_rev, head, cwd), known=known)
    return {"range": label or spec, "base": base, "head": head, "files": files, "components": comps, "tickets": tickets,
            "model": model if model["components"] else None, "drift": drift,
            "diff": graph.diff(graphs["base"], graphs["head"], changed),
            "flow": {"edges": flow, "comp": {p: comp(p) for e in flow for p in e},
                     "doc": {p: cache.doc(p, (head, base_rev)) for e in flow for p in e}}}


def fmt_lines(f):
    """'+N −M' (U+2212 minus), or 'binary'."""
    if f["added"] is None:
        return "binary"
    return f"+{f['added']} −{f['deleted']}"


def file_counts(f):
    """'+N −M', 'binary', or 'submodule old→new' (short shas)."""
    if f.get("submodule"):
        return "submodule " + "\u2192".join(x[:7] for x in f["submodule"] if x)
    return fmt_lines(f)


def sum_lines(files):
    """'+A −D' summed over files (binary counts 0)."""
    a, d = sum(f["added"] or 0 for f in files), sum(f["deleted"] or 0 for f in files)
    return f"+{a} \u2212{d}"


def groups(ch):
    """[(component, files sorted by path)] in diagram order (sorted by name)."""
    return [(c, sorted(fs, key=lambda f: (f["path"], f["old"])))
            for c, fs in sorted(ch["components"].items())]


def summary(ch):
    """1 to 3 text lines above the diagram. Line 1 is the one agents read."""
    files = ch["files"]
    add = sum(f["added"] or 0 for f in files)
    dele = sum(f["deleted"] or 0 for f in files)
    d = ch["diff"]
    count = lambda xs, s: sum(1 for v in xs.values() if v == s)
    first = (f"vchange {ch['range']}: {len(files)} files +{add} \u2212{dele}"
             f" · components {count(d['nodes'], 'changed')} changed,"
             f" {count(d['nodes'], 'added')} added, {count(d['nodes'], 'removed')} removed"
             f" · edges +{count(d['edges'], 'added')} \u2212{count(d['edges'], 'removed')}")
    if ch.get("reduced"):
        first += " · " + ch["reduced"]
    d = ch.get("drift")
    if d and (d["unmapped"] or d["unlabelled"]):
        first += " · " + drift_text(d)
    if ch.get("tickets"):
        first += " · Tickets: " + ", ".join(ch["tickets"])
    return [first, LEGEND]


def drift_text(d):
    """'model: N unmapped files · M edges without a label'."""
    return f"model: {len(d['unmapped'])} unmapped files · {len(d['unlabelled'])} edges without a label"


LEGEND = ("Legend: green = added · red = removed · yellow = changed · grey = unchanged"
          " · dashed arrow = removed import")
