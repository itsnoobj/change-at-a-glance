"""Render the history of a range as one Markdown page: one section per change.

Each section compares the change's last commit with the previous change's
last commit: a component diagram (Mermaid) and the file table. No code diff.
"""
import unicodedata

import change
import gitio
import history
import to_mermaid


def slug(text, seen):
    """The GitHub-style anchor of a heading (github-slugger rules); seen makes it unique."""
    s = "".join(c for c in text.lower()
                if c in " -_" or unicodedata.category(c)[0] in "LMN").replace(" ", "-")
    n, out = seen.get(s, 0), s
    while out in seen:
        n += 1
        out = f"{s}-{n}"
    seen[s] = n
    seen[out] = 0
    return out


def count(xs, status):
    return sum(1 for v in xs.values() if v == status)


def section(c, prev, ch):
    """Markdown of one change: heading, compared-to line, summary, diagram, file table."""
    text = to_mermaid.fit(ch)  # first: it sets the "reduced" note of the summary
    n = len(c["commits"])
    out = [f"## {to_mermaid.md_cell(c['title'])}", "",
           f"compared to: {to_mermaid.md_cell(prev)} ({c['from'][:7]}) → {c['to'][:7]}"
           f" · {n} commit{'' if n == 1 else 's'}", "",
           change.summary(ch)[0], "", to_mermaid.components_md(ch, text)]
    rows = to_mermaid.table(ch)
    return "\n".join(out) + ("\n" + rows if rows else "")


def render(spec, by="ticket", cwd=None):
    """(summary line, Markdown page) for the history of spec."""
    base_rev, cs = history.changes(spec, by, cwd)
    head = gitio.parse_range(spec)[1]
    total = gitio.numstat(base_rev, head, True, cwd)
    first = (f"vchange history {spec}: {len(cs)} change{'' if len(cs) == 1 else 's'}"
             f" · {len(total)} files · {change.sum_lines(total)}")
    toc = ["| # | change | files | +/− | edges +/− |", "|---|---|---|---|---|"]
    body, seen, prev = [], {}, "base"
    with change.Cache(cwd) as cache:
        for i, c in enumerate(cs, 1):
            label = f"{c['from'][:7]}...{c['to'][:7]}"
            ch = change.collect(f"{c['from']}...{c['to']}", cwd, branch="", label=label, cache=cache)
            body.append(section(c, prev, ch))
            e = ch["diff"]["edges"]
            toc.append(f"| {i} | [{to_mermaid.md_cell(c['title'])}](#{slug(c['title'], seen)}) |"
                       f" {len(ch['files'])} | {change.sum_lines(ch['files'])} |"
                       f" +{count(e, 'added')} −{count(e, 'removed')} |")
            prev = c["title"]
    head_md = [f"# vchange history {to_mermaid.md_cell(spec)}", "", first, "", change.LEGEND, "",
               f"One section per change ({'ticket' if by == 'ticket' else 'commit'})."
               " Each diagram compares the change with the change before it.", ""]
    if not cs:
        return first, "\n".join(head_md + ["No commits in this range."]) + "\n"
    return first, "\n".join(head_md + toc) + "\n\n" + "\n".join(body)
