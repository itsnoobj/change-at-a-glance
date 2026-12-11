"""Collect one change (base..head) into a plain dict for the renderers."""
import gitio
import graph


def collect(spec, cwd=None):
    """Build the change model for a range spec like 'main...HEAD'."""
    base, head, three = gitio.parse_range(spec)
    gitio.base_commit(base, head, three, cwd)  # checks both revisions
    files = gitio.numstat(base, head, three, cwd)
    comps = {}
    for f in files:
        f["component"] = graph.component(f["path"])
        comps.setdefault(f["component"], []).append(f)
    return {"range": spec, "files": files, "components": comps}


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
    return [f"vchange {ch['range']}: {len(files)} files +{add} −{dele} "
            f"in {len(ch['components'])} components"]
