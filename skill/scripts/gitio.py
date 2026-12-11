"""All git subprocess calls of vchange live here."""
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


def exists(rev, cwd=None):
    """True if rev names a commit."""
    try:
        git(["rev-parse", "--verify", "-q", f"{rev}^{{commit}}"], cwd)
        return True
    except GitError:
        return False


def default_range(cwd=None):
    """origin/main...HEAD if origin/main exists, else main...HEAD."""
    return "origin/main...HEAD" if exists("origin/main", cwd) else "main...HEAD"


def parse_range(spec):
    """'a..b' or 'a...b' -> (base, head, three_dot). Raise ValueError if not a range."""
    m = re.fullmatch(r"(.+?)(\.\.\.?)(.+)", spec or "")
    if not m or m.group(1).endswith(".") or m.group(3).startswith("."):
        raise ValueError(f"not a range: {spec!r} (use base..head or base...head)")
    return m.group(1), m.group(3), m.group(2) == "..."


def base_commit(base, head, three_dot=True, cwd=None):
    """The commit that the change starts from: the merge base of base and head.

    Also for 'a..b' (three_dot False): new commits on base are not part of the
    change, so they must not show as removed.
    """
    for r in (base, head):
        if not exists(r, cwd):
            raise GitError(f"unknown revision: {r}")
    return git(["merge-base", base, head], cwd).strip()


def _unquote(p):
    """Undo git's C-style quotes around a path ("a\\"b" -> a"b)."""
    if len(p) >= 2 and p[0] == p[-1] == '"':
        b = p[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
        return b.encode("latin-1", "replace").decode("utf-8", "replace")
    return p


def split_rename(path):
    """'a => b' or 'dir/{a => b}/x' -> (old, new). A plain path gives (path, path)."""
    m = re.fullmatch(r"(.*)\{(.*) => (.*)\}(.*)", path)
    if m:
        pre, old, new, post = m.groups()
        norm = lambda s: re.sub(r"/+", "/", s)  # '{ => sub}' leaves 'a//x'
        return norm(pre + old + post), norm(pre + new + post)
    if " => " in path:
        old, new = path.split(" => ", 1)
        return old, new
    return path, path


def parse_numstat(text):
    """Lines of `git diff --numstat -M` -> sorted list of dicts.

    Each dict: path (new path), old (old path), added, deleted (None for binary).
    """
    out = []
    for line in text.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        a, d, p = parts
        old, new = split_rename(_unquote(p))
        binary = a == "-" and d == "-"
        out.append({"path": new, "old": old,
                    "added": None if binary else int(a),
                    "deleted": None if binary else int(d)})
    return sorted(out, key=lambda f: (f["path"], f["old"]))


def numstat(base, head, three_dot=True, cwd=None):
    """Changed files from the merge base of base and head to head (also for '..')."""
    return parse_numstat(git(["diff", "--numstat", "-M", f"{base}...{head}", "--"], cwd))


def ls_tree(rev, cwd=None, kind="blob"):
    """{path: sha} of all entries of kind at rev: 'blob' (files) or 'commit' (submodules)."""
    out = {}
    for rec in git(["ls-tree", "-r", "-z", rev], cwd).split("\0"):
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
    return git(["log", "--format=%s%n%b", f"{base_rev}..{head}"], cwd)


def branch_name(head, cwd=None):
    """Short ref name of head ('HEAD' -> current branch); '' if detached or not a ref."""
    try:
        name = git(["rev-parse", "--abbrev-ref", head], cwd).strip()
    except GitError:
        return ""
    return "" if name == "HEAD" else name
