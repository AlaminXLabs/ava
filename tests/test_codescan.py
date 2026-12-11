"""Phase 2 step 1 tests for ava.core.codescan (pure text analysis, offline).
Run:  python -m unittest tests.test_codescan -v"""
import unittest

from ava.core import codescan as C

PONG = '''NAME = "pong"
DESCRIPTION = "returns pong:<n>. args: {\\"n\\": 1}"
def run(args, cwd=None):
    return "pong:%s" % args.get("n", 0)
'''


def verdict(src):
    return C.scan(src)[0]


class T(unittest.TestCase):
    def test_clean_tool_is_ok(self):
        self.assertEqual(verdict(PONG), "ok")
        self.assertIn("ok", C.report(PONG))

    def test_blocks_dynamic_code(self):
        self.assertEqual(verdict("eval(input())"), "block")
        self.assertEqual(verdict("exec('x=1')"), "block")
        self.assertEqual(verdict("__import__('os')"), "block")

    def test_blocks_shell(self):
        self.assertEqual(verdict("import os\nos.system('ls')"), "block")
        self.assertEqual(
            verdict("import subprocess\nsubprocess.run('ls', shell=True)"),
            "block")

    def test_review_for_plain_subprocess_and_delete(self):
        self.assertEqual(verdict("import subprocess\nsubprocess.run(['ls'])"),
                         "review")
        self.assertEqual(verdict("import os\nos.remove('a')"), "review")

    def test_blocks_secret_paths(self):
        self.assertEqual(verdict("p = '/home/u/.ava/config.json'"), "block")

    def test_hidden_getattr(self):
        self.assertEqual(verdict("import os\ngetattr(os, 'system')('ls')"),
                         "block")

    def test_blocks_risky_imports(self):
        self.assertEqual(verdict("import ctypes"), "block")

    def test_syntax_error_blocks(self):
        v, found = C.scan("def x(:\n")
        self.assertEqual(v, "block")
        self.assertEqual(found[0].rule, "syntax")

    def test_report_lists_lines(self):
        text = C.report("import os\nos.system('ls')")
        self.assertIn("line 2", text)
        self.assertIn("os.system", text)


if __name__ == "__main__":
    unittest.main()
