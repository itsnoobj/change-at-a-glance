"""`vchange model`: the drift of the arch.map model, and a compact context for an
agent that writes the model. File names, purpose lines and import names only:
never file contents."""
import os

import change
import gitio
import graph

MAX_SOURCES = 150  # source file lines in --context, then +k more
MAX_NAMES = 8  # imported names on one edge line, then +k
MAX_DRIFT = 60  # drift lines, then +k more
MAX_FOLDERS = 40  # folder groups in --context
MIN_SPLIT = 100  # a folder with more files than this (and than 1/10 of the repo) is split
MAX_EDGE_LINES = 80  # import edge lines, then +k more


def folder_groups(paths, cap=MAX_FOLDERS):
    """{path: folder group} ('' = the root files). The top folders, then the
    biggest group is split into its subfolders while it has more than
    MIN_SPLIT files and 1/10 of all files, max cap groups. Files of a group
    that are not in a subfolder that got its own group stay in the group."""
    of = {p: p.split("/", 1)[0] if "/" in p else "" for p in paths}
    members, done = {}, set()
    for p, g in of.items():
        members.setdefault(g, []).append(p)
    while True:
        big = sorted((-len(ps), g) for g, ps in members.items()
                     if g and g not in done and len(ps) > max(MIN_SPLIT, len(paths) // 10))
        if not big:
            return of
        g = big[0][1]
        done.add(g)
        subs = {}
        for p in members[g]:
            rest = p[len(g) + 1:]
            if "/" in rest:
                subs.setdefault(g + "/" + rest.split("/", 1)[0], []).append(p)
        room = max(cap - len(members), 0)
        for _, sub in sorted((-len(ps), sub) for sub, ps in subs.items())[:room]:
            members[sub] = subs[sub]
            for p in subs[sub]:
                of[p] = sub
        members[g] = [p for p in members[g] if of[p] == g]
        if not members[g]:
            del members[g]


def folder_name(g):
    return g + "/" if g else graph.ROOT


def snapshot(cwd=None):
    """(model, comp, tree, graph, docs) of HEAD, with the model of the work tree."""
    model = change.load_model(cwd)
    comp = graph.mapper(model["rules"])
    with change.Cache(cwd) as cache:
        g = cache.graph("HEAD", comp, skip_tests=bool(model["components"]))
        tree = cache.tree("HEAD")
        docs = {p: cache.docs.get(sha, "") for p, sha in tree.items()}
    return model, comp, tree, g, docs


def capped(lines, cap, what):
    more = len(lines) - cap
    return lines[:cap] + ([f"+{more} more {what}"] if more > 0 else [])


def drift_lines(d):
    """One line per drift item: 'unmapped: path' and 'no label: a -> b'."""
    return ([f"unmapped: {p}" for p in d["unmapped"]]
            + [f"no label: {a} -> {b}" for a, b in d["unlabelled"]])


def note_lines(model, paths, edges, comp):
    """'note: no files: c' and 'note: no import: a -> b' (graph.stale())."""
    n = graph.stale(model, paths, edges, comp)
    return ([f"note: no files: {c}" for c in n["no_files"]]
            + [f"note: no import: {a} -> {b}" for a, b in n["no_import"]])


def check(cwd=None):
    """(exit code, text): 0 and 'model: ok', or 1 and the drift. Then the
    notes (graph.stale()); they do not change the exit code."""
    model, comp, tree, g, _ = snapshot(cwd)
    if not model["components"]:
        return 1, "model: no model in arch.map (run vchange model --context, then write one)\n"
    d = graph.drift(model, list(tree), g["edges"], comp)
    notes = capped(note_lines(model, list(tree), g["edges"], comp), MAX_DRIFT, "notes")
    if not (d["unmapped"] or d["unlabelled"]):
        return 0, "\n".join(["model: ok"] + notes) + "\n"
    return 1, "\n".join([change.drift_text(d)] + capped(drift_lines(d), MAX_DRIFT, "items") + notes) + "\n"


def context(cwd=None):
    """The compact, deterministic dump for an agent (see the module doc)."""
    model, comp, tree, g, docs = snapshot(cwd)
    paths = sorted(tree)
    group = folder_groups(paths).get
    folders = {}
    for p in paths:
        folders[group(p)] = folders.get(group(p), 0) + 1
    tests = [p for p in paths if graph.is_test(p)]
    src = [p for p in paths if not graph.is_test(p) and (p.endswith(graph.PY_EXT + graph.JS_EXT) or docs[p])]
    if len(src) > MAX_SOURCES:  # each folder group gets its share, so no folder is left out
        share, seen, first, rest = max(2, MAX_SOURCES // len(folders)), {}, [], []
        for p in src:
            seen[group(p)] = seen.get(group(p), 0) + 1
            (first if seen[group(p)] <= share else rest).append(p)
        src = first + rest
    sources = [f"{p}: {docs[p]}" if docs[p] else p for p in src]
    if not model["components"]:  # no model: the edges between folder groups
        comp = lambda p: folder_name(group(p))  # noqa: E731
    names = {}
    for (a, b), ns in g["files"].items():
        if graph.is_test(a):  # a test is not architecture (see graph.build)
            continue
        e = (comp(a), comp(b))
        if e[0] != e[1] and not (model["components"] and any(graph.is_hidden(model, c) for c in e)):
            names.setdefault(e, set()).update(ns)
    edges = []
    for e in sorted(names):
        ns = sorted(names[e])
        text = ", ".join(ns[:MAX_NAMES]) + (f" +{len(ns) - MAX_NAMES}" if len(ns) > MAX_NAMES else "")
        lab = model["edges"].get(e)
        edges.append(f"{e[0]} -> {e[1]}: {text}" + (f" (label: {lab})" if lab else ""))
    d = graph.drift(model, paths, g["edges"], comp) if model["components"] else None
    top = os.path.basename(gitio.toplevel(cwd))
    out = [f"# vchange model context: {top} at {gitio.sha('HEAD', cwd)[:7]} · {len(paths)} files",
           "Write or update the model lines of arch.map from this. Lines ('|' between fields):",
           "  system ID | name · person ID | name [| type] · external ID | name [| type [| db]]",
           "  component ID | name | type | glob, glob | responsibility · edge A -> B | label",
           "Map every file (type Tests or Docs: not a box). Label every import edge with a verb.", "",
           "## Folders", " · ".join(f"{folder_name(k)} {v}" for k, v in sorted(folders.items())), "",
           f"## Source files (path: first docstring or comment line; {len(tests)} test files not listed)"]
    out += capped(sources, MAX_SOURCES, "source files")
    out += ["", "## Import edges (component -> component: imported names)"]
    out += capped(edges, MAX_EDGE_LINES, "edges") or ["none"]
    out += ["", "## Model lines (arch.map)"] + (model["lines"] or ["none"])
    out += ["", "## Drift"]
    if d is None:
        out.append("no model yet: every file is unmapped")
    else:
        out += (capped(drift_lines(d), MAX_DRIFT, "items")
                + capped(note_lines(model, paths, g["edges"], comp), MAX_DRIFT, "notes")) or ["none"]
    return "\n".join(out) + "\n"
