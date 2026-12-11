"""Shared helpers for the tests (not a test module): throwaway git repos."""
import contextlib, importlib.machinery, importlib.util, io, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skill" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
           "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
           "GIT_CONFIG_NOSYSTEM": "1"}
os.environ.update(GIT_ENV)


class Repo:
    """A git repo in a temp folder. Call cleanup() (or use addCleanup)."""

    def __init__(self, branch="main"):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name).resolve()
        self.git("init", "-q", "-b", branch)

    def cleanup(self):
        self._tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                               *args], cwd=self.path, check=True,
                              capture_output=True, text=True).stdout

    def commit(self, msg, files=None, delete=(), rename=()):
        """Write files {path: text}, delete paths, rename (old, new) pairs, then commit."""
        for old, new in rename:
            (self.path / new).parent.mkdir(parents=True, exist_ok=True)
            self.git("mv", old, new)
        for p, text in (files or {}).items():
            f = self.path / p
            f.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(text, bytes):
                f.write_bytes(text)
            else:
                f.write_text(text)
            self.git("add", p)
        for p in delete:
            self.git("rm", "-q", p)
        self.git("commit", "-q", "--allow-empty", "-m", msg)


def new_repo(case, branch="main"):
    """A Repo that is removed when the test case ends."""
    r = Repo(branch)
    case.addCleanup(r.cleanup)
    return r


def quiet(fn, *args, **kw):
    """Call fn; return (result, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        res = fn(*args, **kw)
    return res, out.getvalue(), err.getvalue()


def load_cli():
    """Import the extensionless `vchange` script in-process (so coverage measures it)."""
    path = str(SCRIPTS / "vchange")
    loader = importlib.machinery.SourceFileLoader("vchange_cli", path)
    spec = importlib.util.spec_from_loader("vchange_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@contextlib.contextmanager
def chdir(p):
    old = os.getcwd()
    os.chdir(p)
    try:
        yield
    finally:
        os.chdir(old)
