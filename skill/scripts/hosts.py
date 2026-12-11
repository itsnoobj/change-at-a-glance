"""PR/MR bodies: the vchange block between markers, and gh / glab calls."""
import json
import re
import subprocess

START, END = "<!-- vchange:start -->", "<!-- vchange:end -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)


class HostError(Exception):
    """gh or glab failed or returned something unexpected."""


def block(md):
    return f"{START}\n{md.rstrip()}\n{END}"


def splice(body, md):
    """Body with the vchange block set to md. Only the block changes.

    Replaces the first block and drops any later copies; appends a block if
    there is none.
    """
    body = body or ""
    new = block(md)
    if not BLOCK_RE.search(body):
        return (body.rstrip() + "\n\n" if body.strip() else "") + new + "\n"
    first = [True]

    def sub(_m):
        if first[0]:
            first[0] = False
            return new
        return ""
    return BLOCK_RE.sub(sub, body)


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


class GitHub:
    name, kind = "gh", "PR"

    def view(self, n):
        """(body, base branch, head branch) of PR n."""
        d = _json(run(["gh", "pr", "view", str(n), "--json", "body,baseRefName,headRefName"]), "gh")
        return d.get("body") or "", d["baseRefName"], d["headRefName"]

    def update(self, n, body):
        run(["gh", "pr", "edit", str(n), "--body-file", "-"], stdin=body)


class GitLab:
    name, kind = "glab", "MR"

    def view(self, n):
        """(description, target branch, source branch) of MR n."""
        d = _json(run(["glab", "mr", "view", str(n), "--output", "json"]), "glab")
        return d.get("description") or "", d["target_branch"], d["source_branch"]

    def update(self, n, body):
        run(["glab", "mr", "update", str(n), "--description-file", "-"], stdin=body)
