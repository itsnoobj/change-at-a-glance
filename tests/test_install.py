"""Tests for install.sh. HOME is always a temp folder, never the real home."""
import os, shutil, subprocess, tempfile, unittest
from pathlib import Path

from _util import ROOT

REPO = ROOT.resolve()
SKILL = REPO / "skill"
CLI = SKILL / "scripts" / "vchange"


@unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "install.sh needs bash on a POSIX system")
class Install(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name).resolve()
        self.bin = self.home / ".local" / "bin" / "vchange"
        self.claude = self.home / ".claude" / "skills" / "vchange"
        self.codex = self.home / ".codex" / "skills" / "vchange"

    def sh(self, *args, path="/usr/bin:/bin"):
        env = {"HOME": str(self.home), "PATH": path, "LC_ALL": "C"}
        return subprocess.run(["bash", str(REPO / "install.sh"), *args], env=env,
                              capture_output=True, text=True, timeout=30)

    def assertLink(self, p, target):
        self.assertTrue(p.is_symlink(), p)
        self.assertEqual(os.readlink(p), str(target))

    def test_fresh_install_without_agent_dirs(self):
        r = self.sh()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLink(self.bin, CLI)
        self.assertIn("skip    Claude Code (no ~/.claude)", r.stdout)
        self.assertIn("is not on PATH", r.stderr)
        self.assertFalse((self.home / ".claude").exists())

    def test_install_help_and_uninstall(self):
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()
        bindir = str(self.home / ".local" / "bin")
        r = self.sh(path=f"{bindir}:/usr/bin:/bin")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("not on PATH", r.stderr)
        self.assertLink(self.claude, SKILL)
        self.assertLink(self.codex, SKILL)
        self.assertTrue((self.claude / "SKILL.md").is_file())
        env = {"HOME": str(self.home), "PATH": f"{bindir}:{os.environ['PATH']}"}
        h = subprocess.run(["vchange", "--help"], env=env, capture_output=True, text=True)
        self.assertEqual(h.returncode, 0, h.stderr)
        self.assertIn("vchange diff", h.stdout)
        again = self.sh()
        self.assertIn(f"ok      {self.bin}", again.stdout)
        u = self.sh("--uninstall")
        self.assertEqual(u.returncode, 0, u.stderr)
        for p in (self.bin, self.claude, self.codex):
            self.assertFalse(p.exists() or p.is_symlink(), p)
        self.assertTrue((self.home / ".claude" / "skills").is_dir())

    def test_never_overwrites_foreign_paths(self):
        self.bin.parent.mkdir(parents=True)
        self.bin.write_text("mine")
        r = self.sh()
        self.assertIn("exists and is not a symlink; skipped", r.stderr)
        self.assertEqual(self.bin.read_text(), "mine")
        self.bin.unlink()
        self.bin.symlink_to("/usr/bin/true")
        r = self.sh()
        self.assertIn("not this repo", r.stderr)
        u = self.sh("--uninstall")
        self.assertIn("points outside this repo; left alone", u.stderr)
        self.assertTrue(self.bin.is_symlink())

    def test_updates_old_link_into_repo_and_bad_usage(self):
        self.bin.parent.mkdir(parents=True)
        self.bin.symlink_to(REPO / "old-path")
        r = self.sh()
        self.assertIn("updated", r.stdout)
        self.assertLink(self.bin, CLI)
        self.assertEqual(self.sh("--bogus").returncode, 2)


if __name__ == "__main__":
    unittest.main()
