"""Parse the text of `git diff -M` (unified diff) into files and hunks."""
import re

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")
ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def unquote(s):
    """A path as git prints it: raw, or in C quotes with escapes (octal bytes are UTF-8)."""
    if not s.startswith('"') or not s.endswith('"') or len(s) < 2:
        return s
    out, i, body = bytearray(), 0, s[1:-1]
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            n = body[i + 1]
            if n in "01234567" and re.match(r"[0-7]{3}", body[i + 1:i + 4]):
                out.append(int(body[i + 1:i + 4], 8))
                i += 4
                continue
            out.append(ESCAPES.get(n, ord(n)) if ord(n) < 128 else 92)
            i += 2 if ord(n) < 128 else 1
            continue
        out += c.encode()
        i += 1
    return out.decode("utf-8", "replace")


def strip_prefix(p):
    """'a/x' or 'b/x' -> 'x'; '/dev/null' -> None."""
    if p == "/dev/null":
        return None
    return p[2:] if p[:2] in ("a/", "b/") else p


def header_path(s):
    """The path of a '--- '/'+++ ' line. Git adds a tab after a path with a space
    (also after a quoted one); a path that ends in a real tab is always quoted."""
    return strip_prefix(unquote(s[:-1] if s.endswith("\t") else s))


def git_line_paths(rest):
    """The two paths of a 'diff --git <a> <b>' line (best effort when not quoted)."""
    m = re.fullmatch(r'("(?:\\.|[^"\\])*"|\S+) ("(?:\\.|[^"\\])*")', rest) or \
        re.fullmatch(r'("(?:\\.|[^"\\])*") (.+)', rest)
    if m:
        return strip_prefix(unquote(m.group(1))), strip_prefix(unquote(m.group(2)))
    half = (len(rest) - 1) // 2  # 'a/P b/P': both sides are the same path
    if len(rest) % 2 and rest[half] == " " and rest[:half][2:] == rest[half + 1:][2:]:
        return strip_prefix(rest[:half]), strip_prefix(rest[half + 1:])
    a, _, b = rest.partition(" b/")
    return strip_prefix(a), b


def parse(text):
    """Files of a unified git diff.

    Each file: {"old", "new" (None if absent), "binary", "meta" (extended header
    lines), "hunks": [{"header", "old", "new", "lines": [(kind, text)]}]}, kind
    in ' ', '-', '+', '\\'. Hunk line counts decide where a hunk ends, so a
    removed line that starts with '--- ' is not read as a header.
    """
    files, cur, hunk, left = [], None, None, (0, 0)
    for line in text.split("\n"):
        if hunk is not None and (left[0] > 0 or left[1] > 0 or line.startswith("\\")):
            kind = line[:1] or " "  # an empty line is empty context (some tools strip it)
            body = line[1:]
            hunk["lines"].append((kind, body))
            if kind in " -":
                left = (left[0] - 1, left[1])
            if kind in " +":
                left = (left[0], left[1] - 1)
            continue
        hunk = None
        if line.startswith("diff --git "):
            old, new = git_line_paths(line[len("diff --git "):])
            cur = {"old": old, "new": new, "binary": False, "meta": [], "hunks": []}
            files.append(cur)
        elif cur is None:
            continue
        elif m := HUNK_RE.match(line):
            o, oc, n, nc, sec = m.groups()
            hunk = {"header": line, "old": int(o), "new": int(n), "section": sec, "lines": []}
            left = (1 if oc is None else int(oc), 1 if nc is None else int(nc))
            cur["hunks"].append(hunk)
        elif line.startswith("--- "):
            cur["old"] = header_path(line[4:])
        elif line.startswith("+++ "):
            cur["new"] = header_path(line[4:])
        elif line.startswith(("rename from ", "copy from ")):
            cur["old"] = unquote(line.split(" ", 2)[2])
        elif line.startswith(("rename to ", "copy to ")):
            cur["new"] = unquote(line.split(" ", 2)[2])
        elif line.startswith("Binary files ") or line == "GIT binary patch":
            cur["binary"] = True
        elif line.startswith(("new file mode", "deleted file mode")):
            cur["meta"].append(line)
            if line.startswith("new"):
                cur["old"] = None
            else:
                cur["new"] = None
        elif line:
            cur["meta"].append(line)
    return files


def key(f):
    """(old path, new path) of a parsed file, like the numstat dicts: an added or
    removed file has the same path on both sides."""
    return (f["old"] or f["new"], f["new"] or f["old"])


def size(f):
    """Lines in the hunks of a parsed file."""
    return sum(len(h["lines"]) for h in f["hunks"])
