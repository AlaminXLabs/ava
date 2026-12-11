"""Phase 1 step 1 tests for ava.core.interfaces.
Run:  python -m unittest tests.test_core_interfaces -v
Uses a throw-away AVA_HOME; your real ~/.ava is never touched."""
import os
import tempfile
import unittest

os.environ["AVA_HOME"] = tempfile.mkdtemp(prefix="ava-core-")  # before import

from ava.core import interfaces as I  # noqa: E402


class T(unittest.TestCase):
    def test_result_from_text(self):
        self.assertTrue(I.ToolResult.from_text("hello").ok)
        self.assertFalse(I.ToolResult.from_text("ERROR: x").ok)
        self.assertFalse(I.ToolResult.from_text("DENIED: x").ok)
        self.assertTrue(I.ToolResult.from_text(None).ok)

    def test_level(self):
        self.assertEqual(I.normalize_level("safe"), "safe")
        self.assertEqual(I.normalize_level("weird"), "ask")

    def test_specs(self):
        names = [s.name for s in I.list_specs()]
        for n in ("shell", "files", "web", "memory"):
            self.assertIn(n, names)
        self.assertTrue(all(s.source in I.SOURCES for s in I.list_specs()))

    def test_run_safe_tool(self):
        r = I.run_tool("shell", {"command": "echo hi"})
        self.assertTrue(r.ok)
        self.assertIn("hi", r.output)

    def test_run_blocks_unsafe(self):
        r = I.run_tool("shell", {"command": "rm -rf /"})
        self.assertFalse(r.ok)
        r2 = I.run_tool("shell", {"command": "touch x && echo y"})
        self.assertFalse(r2.ok)

    def test_unknown_tool(self):
        self.assertFalse(I.run_tool("nope", {}).ok)


if __name__ == "__main__":
    unittest.main()
