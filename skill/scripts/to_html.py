"""Render the change as one self-contained HTML page: a side-by-side (split) file diff.

No CDN, no JS: <details> gives the collapse. Old is on the left, new on the right.
"""
import html
import re
import shlex

import change
import udiff

BIG = 2000  # a file with more diff lines than this starts collapsed
LIMIT = 1_500_000  # bytes of file diffs in one page; above it, the biggest diffs are left out
CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
# bidi controls (Trojan Source, CVE-2021-42574), zero-width and other invisible format characters
HIDDEN_RE = re.compile("[\u061c\u200b-\u200f\u2028-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")

CSS = """
:root { --add: #e6ffec; --add-ln: #ccffd8; --del: #ffebe9; --del-ln: #ffd7d5; --line: #d0d7de;
        --muted: #59636e; --hunk: #ddf4ff; --none: #f6f8fa; }
* { box-sizing: border-box; }
body { font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; margin: 0; color: #1f2328; }
.top { padding: 12px 24px 4px; }
.summary { font-weight: 600; margin: 0; }
nav.toc { position: sticky; top: 0; z-index: 2; background: #fff; border-bottom: 1px solid var(--line);
          padding: 4px 24px; max-height: 28vh; overflow: auto; }
nav.toc summary { cursor: pointer; font-weight: 600; }
nav.toc ul { margin: 2px 0; padding-left: 18px; }
nav.toc li { list-style: none; }
nav.toc a { color: #0969da; text-decoration: none; }
nav.toc a:hover { text-decoration: underline; }
main { padding: 8px 24px 48px; }
section.comp > h2 { font-size: 16px; margin: 20px 0 8px; scroll-margin-top: 30vh; }
details.file { border: 1px solid var(--line); border-radius: 6px; margin: 0 0 12px; scroll-margin-top: 30vh; }
details.file > summary { cursor: pointer; padding: 6px 10px; background: var(--none);
                         border-bottom: 1px solid var(--line); font: 13px ui-monospace, SFMono-Regular, Menlo, monospace; }
details.file:not([open]) > summary { border-bottom: 0; }
.st { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 6px; }
.st.added { background: #1a7f37; } .st.removed { background: #cf222e; } .st.changed { background: #bf8700; }
.n-add { color: #1a7f37; } .n-del { color: #cf222e; } .note { color: var(--muted); }
.show { display: none; color: #0969da; margin-left: 8px; }
details.file:not([open]) .show { display: inline; }
.grid { display: grid; grid-template-columns: max-content minmax(0, 1fr) max-content minmax(0, 1fr);
        width: 100%; font: 12px/20px ui-monospace, SFMono-Regular, Menlo, monospace; }
.grid > div { white-space: pre-wrap; overflow-wrap: anywhere; tab-size: 4; padding: 0 8px; }
.ln { color: var(--muted); text-align: right; user-select: none; min-width: 4em; }
.c { min-width: 0; }
.ln.r { border-left: 1px solid var(--line); }
.del { background: var(--del); } .ln.del { background: var(--del-ln); }
.add { background: var(--add); } .ln.add { background: var(--add-ln); }
.none { background: var(--none); }
.hunk { grid-column: 1 / -1; color: var(--muted); background: var(--hunk); }
.ctl, .warn { color: #fff; background: #cf222e; border-radius: 3px; }
.ctl { padding: 0 2px; } .warn { font: 600 11px system-ui, sans-serif; padding: 1px 6px; margin-left: 8px; }
.c.nonl::after { content: "no newline at end of file"; margin-left: 8px; padding: 0 4px; border-radius: 3px;
                 font: 11px system-ui, sans-serif; color: var(--muted); border: 1px solid var(--line); }
.msg { padding: 8px 10px; color: var(--muted); }
"""


def esc(text):
    """HTML text with control characters made visible (tabs stay tabs). Bidi and
    other invisible characters become a red <U+XXXX> marker."""
    vis = CTRL_RE.sub(lambda m: chr(0x2421 if m.group(0) == "\x7f" else 0x2400 + ord(m.group(0))), text)
    return HIDDEN_RE.sub(lambda m: f'<span class="ctl">&lt;U+{ord(m.group(0)):04X}&gt;</span>',
                         html.escape(vis, quote=False))


def hidden(pf):
    """True if a parsed file has an invisible character in its path or diff lines."""
    texts = [pf["old"] or "", pf["new"] or ""] + [t for h in pf["hunks"] for _, t in h["lines"]]
    return any(HIDDEN_RE.search(t) for t in texts)


def rows(hunk):
    """Split-view rows of one hunk: (old_no, old_text, old_kind, new_no, new_text, new_kind).

    A run of removed lines pairs with the next run of added lines. A '\\ No
    newline at end of file' line adds "nonl" to the kind of the line before it.
    """
    out, o, n, dels, adds, last = [], hunk["old"], hunk["new"], [], [], []
    none = ["", "", "none"]

    def flush():
        for i in range(max(len(dels), len(adds))):
            out.append((dels[i] if i < len(dels) else none, adds[i] if i < len(adds) else none))
        dels.clear()
        adds.clear()

    for kind, text in hunk["lines"]:
        if kind == "-":
            if adds:
                flush()
            dels.append([o, text, "del"])
            last = [dels[-1]]
            o += 1
        elif kind == "+":
            adds.append([n, text, "add"])
            last = [adds[-1]]
            n += 1
        elif kind == "\\":
            for x in last:
                x[2] = (x[2] + " nonl").strip()
        else:
            flush()
            last = [[o, text, ""], [n, text, ""]]
            out.append(tuple(last))
            o, n = o + 1, n + 1
    flush()
    return [(*a, *b) for a, b in out]


def grid(pf):
    """The split-view grid of one parsed file."""
    out = ['<div class="body"><div class="grid">']
    for h in pf["hunks"]:
        out.append(f'<div class="hunk">{esc(h["header"])}</div>')
        for r in rows(h):
            ol, ot, ok, nl, nt, nk = r
            out.append(f'<div class="ln {ok}">{ol}</div><div class="c {ok}">{esc(ot)}</div>'
                       f'<div class="ln r {nk}">{nl}</div><div class="c {nk}">{esc(nt)}</div>')
    out.append("</div></div>")
    return "".join(out)


MODE_KIND = {"120000": "symlink", "160000": "submodule"}


def kind(mode):
    """'file', 'symlink' or 'submodule' for a git file mode."""
    return MODE_KIND.get(mode, "file")


def merged(files):
    """{key: parsed file}. A type change (file -> symlink) is two blocks with the
    same key: merge their hunks and meta lines, and note the type change."""
    out = {}
    for p in files:
        k = udiff.key(p)
        if k not in out:
            out[k] = p
            continue
        q = out[k]
        q["hunks"] += p["hunks"]
        q["meta"] += p["meta"]
        q["binary"] = q["binary"] or p["binary"]
        modes = {m.split()[0]: m.split()[-1] for m in q["meta"]
                 if m.startswith(("deleted file mode ", "new file mode "))}
        if "deleted" in modes and "new" in modes:
            q["type"] = f"{kind(modes['deleted'])} \u2192 {kind(modes['new'])}"
    return out


def crlf(pf):
    """If every diff line of a parsed file ends in CR (a CRLF file), remove one CR
    from each line and return True. A file with mixed endings keeps its ␍ marks."""
    lines = [h["lines"] for h in pf["hunks"]]
    texts = [t for ls in lines for k, t in ls if k != "\\"]
    if not texts or not all(t.endswith("\r") for t in texts):
        return False
    for ls in lines:
        ls[:] = [(k, t if k == "\\" else t[:-1]) for k, t in ls]
    return True


def file_parts(f, pf):
    """(summary html, body html, big) of one file: header, then the split diff."""
    lines = udiff.size(pf) if pf else 0
    counts = change.file_counts(f)
    if counts.startswith("+"):
        a, d = counts.split(" ")
        counts = f'<span class="n-add">{a}</span> <span class="n-del">{d}</span>'
    else:
        counts = f'<span class="note">{esc(counts)}</span>'
    warn = '<span class="warn">hidden characters</span>' if pf and hidden(pf) else ""
    if pf and crlf(pf):
        warn = ' <span class="note">CRLF</span>' + warn
    if pf and pf.get("type"):
        warn = f' <span class="note">type change: {esc(pf["type"])}</span>' + warn
    head = (f'<summary><span class="st {f["status"]}"></span>{esc(change.file_name(f))} {counts}{warn}'
            f'<span class="show">show ({lines:,} diff lines)</span></summary>')
    if pf is None:
        body = '<div class="msg">not in git diff output</div>'
    elif f["added"] is None or pf["binary"]:
        body = '<div class="msg">binary file not shown</div>'
    elif not pf["hunks"]:
        body = f'<div class="msg">{esc("; ".join(pf["meta"]) or "no line changes")}</div>'
    else:
        body = grid(pf)
    return head, body, lines > BIG


def over_limit(sizes, limit):
    """Indexes of the biggest bodies to leave out until the sum of sizes is at most limit."""
    total, out = sum(sizes), set()
    for j in sorted(range(len(sizes)), key=lambda j: (-sizes[j], j)):
        if total <= limit:
            break
        out.add(j)
        total -= sizes[j]
    return out


def render(ch, diff_text, limit=LIMIT):
    """The full HTML page: files grouped by component (diagram order), split diff per file.

    If the file diffs are more than limit bytes, the biggest ones are left out
    (with a git diff command to see them) until the rest fits.
    """
    parsed = merged(udiff.parse(diff_text))
    groups = change.groups(ch)
    files = [f for _, fs in groups for f in fs]
    parts = [file_parts(f, parsed.get((f["old"], f["path"]))) for f in files]
    cut = over_limit([len(b.encode()) for _, b, _ in parts], limit)
    rng = f"{ch.get('base', 'BASE')}...{ch.get('head', 'HEAD')}"
    toc, body, i = [], [], 0
    for ci, (comp, fs) in enumerate(groups):
        title = f"{comp} · {len(fs)} file{'' if len(fs) == 1 else 's'} {change.sum_lines(fs)}"
        items, blocks = [], []
        for f in fs:
            items.append(f'<li><a href="#f{i}">{esc(change.file_name(f))}</a> '
                         f'<span class="note">{esc(change.file_counts(f))}</span></li>')
            head, blk, big = parts[i]
            if i in cut:
                cmd = shlex.join(["git", "diff", rng, "--", f["path"]])
                blk, big = f'<div class="msg">not shown (page size limit). Run: <code>{esc(cmd)}</code></div>', True
            blocks.append(f'<details class="file" id="f{i}"{"" if big else " open"}>{head}{blk}</details>')
            i += 1
        toc.append(f'<li><a href="#c{ci}">{esc(comp)}</a> <span class="note">'
                   f'{esc(title[len(comp) + 3:])}</span><ul>{"".join(items)}</ul></li>')
        body.append(f'<section class="comp" id="c{ci}"><h2>{esc(title)}</h2>{"".join(blocks)}</section>')
    if not groups:
        body.append('<p class="msg">no changes</p>')
    note = (f'<p class="note">{len(cut)} of {len(files)} file diffs are not shown: the page size limit is '
            f'{limit / 1e6:g} MB, and the biggest diffs go first. Each one has a git diff command.</p>'
            if cut else "")
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{html.escape('vchange ' + ch['range'] + ' files', quote=False)}</title>\n<style>{CSS}</style>\n</head>\n<body>\n"
            f'<div class="top"><p class="summary">{esc(change.summary(ch)[0])}</p>{note}</div>\n'
            f'<nav class="toc"><details open><summary>Files</summary><ul>{"".join(toc)}</ul></details></nav>\n'
            f'<main>\n{"".join(body)}\n</main>\n</body>\n</html>\n')
