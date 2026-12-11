"""All git subprocess calls of vchange live here."""
import os
import re
import subprocess


class GitError(Exception):
    """A git command failed or a revision is not known."""


def git(args, cwd=None):
    """Run git with args; return stdout as text. Raise GitError on failure."""
    try:
        p = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd,
                           capture_output=True)
    except OSError as e:
        raise GitError(f"cannot run git: {e}") from None
    if p.returncode != 0:
        msg = p.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GitError(msg[0] if msg else f"git {' '.join(args)} failed")
    return p.stdout.decode("utf-8", "replace")


def toplevel(cwd=None):
    """The root folder of the git work tree."""
    return git(["rev-parse", "--show-toplevel"], cwd).strip()


def sha(rev, cwd=None):
    """The full commit sha of rev."""
    return git(["rev-parse", "--verify", f"{rev}^{{commit}}"], cwd).strip()


def exclude(pattern, cwd=None):
    """Add pattern to .git/info/exclude once (git ignores it, nothing to commit)."""
    path = os.path.join(cwd or os.getcwd(), git(["rev-parse", "--git-path", "info/exclude"], cwd).strip())
    text = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
    if pattern in (line.strip() for line in text.splitlines()):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(("\n" if text and not text.endswith("\n") else "") + pattern + "\n")


def exists(rev, cwd=None):
    """True if rev names a commit."""
    try:
        git(["rev-parse", "--verify", "-q", f"{rev}^{{commit}}"], cwd)
        return True
    except GitError:
        return False


DEFAULT_BASES = ("origin/HEAD", "origin/main", "main", "origin/master", "master")


def default_range(cwd=None):
    """<base>...HEAD for the first base in DEFAULT_BASES that exists."""
    for b in DEFAULT_BASES:
        if exists(b, cwd):
            return f"{b}...HEAD"
    raise GitError(f"no default base ({', '.join(DEFAULT_BASES)} not found); give a RANGE")


def parse_range(spec):
    """'a..b' or 'a...b' -> (base, head, three_dot). An empty side is HEAD, like git.

    Raise ValueError if spec is not a range.
    """
    m = re.fullmatch(r"(.*?)(\.\.\.?)(.*)", spec or "")
    if not m or m.group(1).endswith(".") or m.group(3).startswith("."):
        raise ValueError(f"not a range: {spec!r} (use base...head)")
    return m.group(1) or "HEAD", m.group(3) or "HEAD", m.group(2) == "..."


def base_commit(base, head, three_dot=True, cwd=None):
    """The commit that the change starts from: the merge base of base and head.

    Also for 'a..b' (three_dot False): new commits on base are not part of the
    change, so they must not show as removed.
    """
    for r in (base, head):
        if not exists(r, cwd):
            raise GitError(f"unknown revision: {r}")
    return git(["merge-base", base, head], cwd).strip()


def parse_numstat(text):
    """Output of `git diff --numstat -z -M` -> sorted list of dicts.

    Each dict: path (new path), old (old path), added, deleted (None for binary).
    With -z, paths are raw (no quotes) and a rename gives old and new as
    separate fields, so a name like 'a => b' is not read as a rename.
    """
    out, fields, i = [], text.split("\0"), 0
    while i < len(fields):
        parts = fields[i].split("\t", 2)
        i += 1
        if len(parts) != 3:
            continue
        a, d, p = parts
        if p:
            old = new = p
        else:  # rename: old and new are the next two fields
            old, new = fields[i:i + 2]
            i += 2
        binary = a == "-" and d == "-"
        out.append({"path": new, "old": old,
                    "added": None if binary else int(a),
                    "deleted": None if binary else int(d)})
    return sorted(out, key=lambda f: (f["path"], f["old"]))


# Flags for every `git diff`: they pin the output against user config (color.ui,
# diff.external, textconv, diff.noprefix, diff.mnemonicPrefix, diff.relative).
DIFF_FLAGS = ["-M", "--no-color", "--no-ext-diff", "--no-textconv", "--no-relative",
              "--src-prefix=a/", "--dst-prefix=b/"]


def numstat(base, head, three_dot=True, cwd=None):
    """Changed files from the merge base of base and head to head (also for '..')."""
    return parse_numstat(git(["diff", "--numstat", "-z", *DIFF_FLAGS, f"{base}...{head}", "--"], cwd))


def patch(base, head, cwd=None):
    """Unified diff text (-U3, renames) from the merge base of base and head to head.

    DIFF_FLAGS pin the format against user config; submodules give short lines.
    """
    return git(["diff", *DIFF_FLAGS, "--submodule=short", "-U3", f"{base}...{head}", "--"], cwd)


def ls_tree(rev, cwd=None, kind="blob"):
    """{path: sha} of all entries of kind at rev: 'blob' (files) or 'commit' (submodules)."""
    out = {}
    for rec in git(["ls-tree", "-r", "-z", "--full-tree", rev], cwd).split("\0"):
        meta, _, path = rec.partition("\t")
        parts = meta.split()
        if len(parts) == 3 and parts[1] == kind:
            out[path] = parts[2]
    return out


class BlobReader:
    """One `git cat-file --batch` process that serves many blobs by sha."""

    def __init__(self, cwd=None):
        try:
            self.p = subprocess.Popen(["git", "cat-file", "--batch"], cwd=cwd,
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)
        except OSError as e:
            raise GitError(f"cannot run git: {e}") from None

    def read(self, sha):
        """Bytes of the blob, or None if git does not have it."""
        self.p.stdin.write(sha.encode() + b"\n")
        self.p.stdin.flush()
        head = self.p.stdout.readline().split()
        if len(head) != 3:
            return None
        data = self.p.stdout.read(int(head[2]))
        self.p.stdout.read(1)  # the newline after the content
        return data

    def close(self):
        self.p.stdin.close()
        self.p.stdout.close()
        self.p.wait()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def show(rev, path, cwd=None):
    """Text of the file at path in rev, or None if it is not there."""
    try:
        return git(["cat-file", "-p", f"{rev}:{path}"], cwd)
    except GitError:
        return None


def messages(base_rev, head, cwd=None):
    """Subjects and bodies of the commits in base_rev..head."""
    return git(["log", "--no-color", "--format=%s%n%b", f"{base_rev}..{head}"], cwd)


def first_parents(base_rev, head, cwd=None):
    """[(sha, subject)] of the first-parent commits in base_rev..head, oldest first."""
    out = git(["rev-list", "--reverse", "--first-parent", "--no-commit-header",
               "--format=%H%x00%s", f"{base_rev}..{head}"], cwd)
    return [tuple(line.split("\0", 1)) for line in out.splitlines() if "\0" in line]


def branch_name(head, cwd=None):
    """Short ref name of head ('HEAD' -> current branch); '' if detached or not a ref."""
    try:
        name = git(["rev-parse", "--abbrev-ref", head], cwd).strip()
    except GitError:
        return ""
    return "" if name == "HEAD" else name
