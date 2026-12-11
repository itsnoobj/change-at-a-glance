"""Collect one change (base..head) into a plain dict for the renderers."""
import os

import gitio
import graph

ARCH_MAP = "arch.map"


def load_archmap(cwd=None):
    """Rules from arch.map in the root of the work tree ([] if there is none)."""
    path = os.path.join(gitio.toplevel(cwd), ARCH_MAP)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return graph.parse_archmap(f.read())


def collect(spec, cwd=None):
    """Build the change model for a range spec like 'main...HEAD'."""
    base, head, three = gitio.parse_range(spec)
    base_rev = gitio.base_commit(base, head, three, cwd)
    files = gitio.numstat(base, head, three, cwd)
    comp = graph.mapper(load_archmap(cwd))
    trees = {"base": gitio.ls_tree(base_rev, cwd), "head": gitio.ls_tree(head, cwd)}
    cache = {}
    with gitio.BlobReader(cwd) as blobs:
        def read(path, sha):
            if sha not in cache:
                cache[sha] = graph.raw_imports(path, blobs.read(sha) or b"")
            return cache[sha]
        graphs = {k: graph.build(t, read, comp) for k, t in trees.items()}
    comps, changed = {}, set()
    for f in files:
        f["component"] = comp(f["path"])
        f["status"] = ("added" if f["old"] not in trees["base"] else
                       "removed" if f["path"] not in trees["head"] else "changed")
        comps.setdefault(f["component"], []).append(f)
        changed |= {f["component"], comp(f["old"])}
    return {"range": spec, "files": files, "components": comps,
            "diff": graph.diff(graphs["base"], graphs["head"], changed)}


def fmt_lines(f):
    """'+N −M' (U+2212 minus), or 'binary'."""
    if f["added"] is None:
        return "binary"
    return f"+{f['added']} −{f['deleted']}"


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
    return [first, LEGEND]


LEGEND = ("Legend: green = added · red = removed · yellow = changed · grey = unchanged"
          " · dashed arrow = removed import")
