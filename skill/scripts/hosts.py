"""PR/MR bodies: the vchange block between markers, and gh / glab calls."""
import json
import re
import subprocess

START, END = "<!-- vchange:start -->", "<!-- vchange:end -->"
FENCE_RE = re.compile(r" {0,3}(`{3,}|~{3,})")


class HostError(Exception):
    """gh or glab failed or returned something unexpected."""


def block(md):
    return f"{START}\n{md.rstrip()}\n{END}"


def blocks(lines):
    """(i, j) line spans of our blocks: START and END each alone on a line,
    outside fenced code, with no other START between them."""
    out, fence, start = [], None, None
    for i, line in enumerate(lines):
        text = line.rstrip("\r\n")
        m = FENCE_RE.match(text)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                    and not text[m.end():].strip():
                fence = None
            continue
        if m:
            fence = m.group(1)
        elif text.strip() == START:
            start = i
        elif text.strip() == END and start is not None:
            out.append((start, i))
            start = None
    return out


def splice(body, md):
    """Body with the vchange block set to md. Never changes text outside our blocks.

    Replaces the first block and drops later copies. If there is no well-formed
    block (see blocks()), appends a new one and leaves the rest as it is.
    """
    body = body or ""
    new = block(md)
    lines = body.splitlines(keepends=True)
    spans = blocks(lines)
    if not spans:
        return (body.rstrip() + "\n\n" if body.strip() else "") + new + "\n"
    out, prev = [], 0
    for k, (i, j) in enumerate(spans):
        out += lines[prev:i]
        if k == 0:
            end = lines[j][len(lines[j].rstrip("\r\n")):]
            out.append(new + end)
        prev = j + 1
    return "".join(out + lines[prev:])


def run(cmd, stdin=None):
    try:
        p = subprocess.run(cmd, input=stdin, capture_output=True, text=True)
    except OSError:
        raise HostError(f"{cmd[0]} not found on PATH") from None
    if p.returncode != 0:
        msg = (p.stderr.strip() or p.stdout.strip()).splitlines()
        raise HostError(f"{cmd[0]} failed: {msg[0] if msg else p.returncode}")
    return p.stdout


def _json(text, tool):
    try:
        return json.loads(text)
    except ValueError:
        raise HostError(f"{tool} returned no JSON") from None


def _need(d, keys, tool):
    try:
        v = d
        for k in keys:
            v = v[k]
        return v
    except (KeyError, TypeError):
        raise HostError(f"{tool} returned no {'.'.join(keys)}; use --range") from None


class GitHub:
    name, kind = "gh", "PR"

    def head_ref(self, n):
        """The ref on origin that holds the head commit of PR n."""
        return f"pull/{n}/head"

    def view(self, n):
        """{body, base, head, base_sha, head_sha} of PR n (branch names and commits)."""
        d = _json(run(["gh", "pr", "view", str(n), "--json",
                       "body,baseRefName,headRefName,baseRefOid,headRefOid"]), "gh")
        return {"body": d.get("body") or "", "base": d["baseRefName"], "head": d["headRefName"],
                "base_sha": _need(d, ["baseRefOid"], "gh"), "head_sha": _need(d, ["headRefOid"], "gh")}

    def update(self, n, body):
        run(["gh", "pr", "edit", str(n), "--body-file", "-"], stdin=body)


class GitLab:
    name, kind = "glab", "MR"

    def head_ref(self, n):
        """The ref on origin that holds the head commit of MR n."""
        return f"merge-requests/{n}/head"

    def view(self, n):
        """{body, base, head, base_sha, head_sha} of MR n (branch names and commits)."""
        d = _json(run(["glab", "mr", "view", str(n), "--output", "json"]), "glab")
        return {"body": d.get("description") or "", "base": d["target_branch"],
                "head": d["source_branch"], "base_sha": _need(d, ["diff_refs", "base_sha"], "glab"),
                "head_sha": _need(d, ["diff_refs", "head_sha"], "glab")}

    def update(self, n, body):
        run(["glab", "mr", "update", str(n), "--description-file", "-"], stdin=body)
