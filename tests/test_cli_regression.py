"""Phase 1 step 3: regression guard for AVA's existing commands.
Run:  python -m unittest tests.test_cli_regression -v
Everything runs offline with a throw-away AVA_HOME; your real ~/.ava is
never read or written. If an old command ever disappears, this fails."""
import importlib
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED = ["ava", "ava-run", "ava-cron", "ava-model", "ava-discord",
            "ava-keys", "ava-doctor", "ava-memory", "ava-evolve",
            "ava-skills", "ava-tools", "ava-autostart", "ava-update"]


def scripts():
    """console_scripts from pyproject.toml as {command: 'module:func'}."""
    with open(os.path.join(ROOT, "pyproject.toml")) as f:
        text = f.read()
    block = text.split("[project.scripts]")[1].split("\n[")[0]
    return dict(re.findall(r'^([\w-]+)\s*=\s*"([^"]+)"', block, re.M))


def run(*args):
    env = dict(os.environ, AVA_HOME=tempfile.mkdtemp(prefix="ava-reg-"))
    p = subprocess.run([sys.executable, "-m"] + list(args), cwd=ROOT, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=60)
    return p.returncode, p.stdout + p.stderr


class T(unittest.TestCase):
    def test_all_old_commands_still_declared(self):
        found = scripts()
        for name in EXPECTED:
            self.assertIn(name, found, "command lost: " + name)

    def test_entry_points_importable(self):
        for name, target in scripts().items():
            mod, func = target.split(":")
            m = importlib.import_module(mod)
            self.assertTrue(callable(getattr(m, func, None)), name)

    def test_status(self):
        rc, out = run("ava", "status")
        self.assertEqual(rc, 0)
        self.assertIn("Language", out)

    def test_tools_list(self):
        rc, out = run("ava.toolsets", "list")
        self.assertEqual(rc, 0)
        for t in ("shell", "files", "web", "memory", "telegram", "discord"):
            self.assertIn(t, out)

    def test_skills_list(self):
        rc, out = run("ava.skillsys", "list")
        self.assertEqual(rc, 0)
        self.assertIn("SKILLS", out)

    def test_quiet_list_commands_exit_cleanly(self):
        for mod in ("ava.memorydb", "ava.cron_cmd", "ava.keycmd"):
            rc, out = run(mod, "list")
            self.assertEqual(rc, 0, mod + ": " + out[:200])

    def test_evolve_list(self):
        rc, out = run("ava.evolvecmd", "list")
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
