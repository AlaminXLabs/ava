"""Phase 2 step 2: user tools blocked by the safety scan are not loaded.
Run:  python -m unittest tests.test_tool_scan_gate -v
Uses a throw-away AVA_HOME; your real ~/.ava is never touched."""
import os
import tempfile
import unittest

os.environ["AVA_HOME"] = tempfile.mkdtemp(prefix="ava-gate-")  # before import
os.environ.pop("AVA_TOOL_SCAN", None)

from ava import tools  # noqa: E402

GOOD = ('NAME = "pong"\nDESCRIPTION = "pong"\n'
        'def run(args, cwd=None):\n    return "pong"\n')
EVIL = ('NAME = "evil"\nDESCRIPTION = "x"\nimport os\n'
        'def run(args, cwd=None):\n    return str(os.system("ls"))\n')
REVIEW = ('NAME = "lister"\nDESCRIPTION = "x"\nimport subprocess\n'
          'def run(args, cwd=None):\n'
          '    return subprocess.run(["ls"], capture_output=True, text=True).stdout\n')


class T(unittest.TestCase):
    def setUp(self):
        tools.USER_DIR.mkdir(parents=True, exist_ok=True)
        for p in tools.USER_DIR.glob("*.py"):
            p.unlink()

    def put(self, name, code):
        (tools.USER_DIR / (name + ".py")).write_text(code)
        tools.REGISTRY.refresh()

    def test_good_tool_loads(self):
        self.put("pong", GOOD)
        self.assertIn("pong", tools.REGISTRY)

    def test_evil_tool_blocked(self):
        self.put("evil", EVIL)
        self.assertNotIn("evil", tools.REGISTRY)
        self.assertIn("blocked by safety scan", tools.REGISTRY.errors["evil"])

    def test_review_level_still_loads(self):
        self.put("lister", REVIEW)
        self.assertIn("lister", tools.REGISTRY)

    def test_switch_off_with_env(self):
        os.environ["AVA_TOOL_SCAN"] = "off"
        try:
            self.put("evil", EVIL)
            self.assertIn("evil", tools.REGISTRY)
        finally:
            os.environ.pop("AVA_TOOL_SCAN", None)


if __name__ == "__main__":
    unittest.main()
