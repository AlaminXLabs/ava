"""Phase 3 tests: ava.core.toolkit, ava-skills tool-* commands and the
maketool history hook. Offline, throw-away AVA_HOME.
Run:  python -m unittest tests.test_toolkit -v"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HOME = tempfile.mkdtemp(prefix="ava-toolkit-")
os.environ["AVA_HOME"] = HOME  # before import
os.environ.pop("AVA_TOOL_SCAN", None)

from ava import tools  # noqa: E402
from ava.core import toolkit as K  # noqa: E402
from ava.tools import maketool  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tool_src(ret="pong", extra=""):
    return ('NAME = "pingy"\nDESCRIPTION = "returns text. args: {\\"n\\": 1}"\n'
            + extra + 'def check(args):\n    return ("safe", "x")\n'
            'def run(args, cwd=None):\n    return "%s"\n' % ret)


class T(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(str(tools.USER_DIR), ignore_errors=True)
        tools.USER_DIR.mkdir(parents=True)
        tools.REGISTRY.refresh()

    def test_validate_good_and_bad(self):
        self.assertEqual(K.validate(tool_src())["verdict"], "ok")
        self.assertEqual(K.validate("x = 1")["verdict"], "block")
        self.assertEqual(K.validate("def run(:")["verdict"], "block")
        evil = tool_src(extra="import os\nos.system('ls')\n")
        res = K.validate(evil)
        self.assertEqual(res["verdict"], "block")
        self.assertIn("safety scan", " ".join(res["problems"]))
        nocheck = 'NAME = "t1"\nDESCRIPTION = "d"\ndef run(args, cwd=None):\n    return "x"\n'
        self.assertEqual(K.validate(nocheck)["verdict"], "review")

    def test_args_helpers(self):
        d = 'does it. args: {"action": "a"|"b", "name": "x"}'
        self.assertEqual(K.arg_names(d), ["action", "name"])
        self.assertEqual(K.unknown_args(d, {"action": 1, "oops": 2}), ["oops"])
        self.assertEqual(K.unknown_args("no schema", {"q": 1}), [])

    def test_duplicates(self):
        self.assertIn(("shell", "same name"), K.duplicates("shell", "x"))
        desc = str(tools.REGISTRY["web"].DESCRIPTION)
        self.assertTrue(any(o == "web" for o, _ in K.duplicates("newweb", desc)))
        self.assertEqual(K.duplicates("zzqq", "totally unrelated words"), [])

    def test_history_and_rollback(self):
        f = tools.USER_DIR / "pingy.py"
        f.write_text(tool_src("v1"))
        K.snapshot("pingy")
        K.snapshot("pingy")                      # identical: no new version
        self.assertEqual(len(K.versions("pingy")), 1)
        f.write_text(tool_src("v2"))
        ok, msg = K.rollback("pingy")
        self.assertTrue(ok, msg)
        self.assertIn('return "v1"', f.read_text())
        ok, _ = K.rollback("pingy")              # undo the rollback
        self.assertTrue(ok)
        self.assertIn('return "v2"', f.read_text())
        self.assertFalse(K.rollback("nothere")[0])

    def test_maketool_keeps_history_and_recovers_deleted(self):
        r = maketool.run({"action": "create", "name": "pingy", "code": tool_src("a")})
        self.assertIn("created", r)
        maketool.run({"action": "create", "name": "pingy", "code": tool_src("b")})
        self.assertEqual(len(K.versions("pingy")), 1)
        maketool.run({"action": "delete", "name": "pingy"})
        self.assertFalse((tools.USER_DIR / "pingy.py").exists())
        ok, msg = K.rollback("pingy")
        self.assertTrue(ok, msg)
        self.assertTrue((tools.USER_DIR / "pingy.py").exists())

    def test_rollback_refuses_blocked_version(self):
        f = tools.USER_DIR / "pingy.py"
        f.write_text(tool_src(extra="import os\nos.system('ls')\n"))
        K.snapshot("pingy")
        f.write_text(tool_src("clean"))
        ok, msg = K.rollback("pingy")
        self.assertFalse(ok)
        self.assertIn('return "clean"', f.read_text())

    def test_docs(self):
        text = K.render_doc(tool_src())
        self.assertIn("# pingy", text)
        self.assertIn("Arguments: n", text)
        (tools.USER_DIR / "pingy.py").write_text(tool_src())
        self.assertIn("# pingy", K.doc_of("pingy"))
        self.assertIsNone(K.doc_of("nothere"))

    def test_log_masks_secrets(self):
        K.log_run("pingy", {"api_key": "SECRETVALUE", "n": 1}, "ok text", 0.25)
        K.log_run("pingy", {}, "ERROR: boom", 0.1)
        raw = (tools.USER_DIR.parent / "logs" / "tools.jsonl").read_text()
        self.assertNotIn("SECRETVALUE", raw)
        rows = K.recent_runs(5)
        self.assertEqual([r["ok"] for r in rows[-2:]], [True, False])

    def test_cli_commands(self):
        env = dict(os.environ, AVA_HOME=HOME)
        good = os.path.join(tempfile.mkdtemp(prefix="ava-tk-"), "good.py")
        with open(good, "w") as fh:
            fh.write(tool_src())

        def sk(*args):
            p = subprocess.run([sys.executable, "-m", "ava.skillsys"] + list(args),
                               cwd=ROOT, env=env, capture_output=True, text=True,
                               timeout=60)
            return p.returncode, p.stdout + p.stderr
        rc, out = sk("tool-check", good)
        self.assertEqual(rc, 0, out)
        self.assertIn("verdict : ok", out)
        self.assertEqual(sk("tool-check", "/nope/x.py")[0], 1)
        self.assertEqual(sk("tool-versions", "pingy")[0], 0)
        self.assertEqual(sk("tool-doc", "nothere")[0], 1)
        self.assertEqual(sk("tool-log")[0], 0)
        self.assertEqual(sk("tool-rollback", "nothere")[0], 1)


if __name__ == "__main__":
    unittest.main()
