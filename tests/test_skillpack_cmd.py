"""Phase 2 step 4: ava-skills pack / inspect-pack / install-pack (offline).
Run:  python -m unittest tests.test_skillpack_cmd -v
Uses a throw-away AVA_HOME; your real ~/.ava is never touched."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="ava-packcmd-")
GOOD = ('---\nname: demo-skill\ndescription: "Demo skill"\nversion: 1.0.0\n---\n'
        '## When to Use\nListing.\n## Procedure\n1. Run it.\n')


def sk(*args, stdin=""):
    env = dict(os.environ, AVA_HOME=HOME)
    p = subprocess.run([sys.executable, "-m", "ava.skillsys"] + list(args),
                       cwd=ROOT, env=env, input=stdin, capture_output=True,
                       text=True, timeout=60)
    return p.returncode, p.stdout + p.stderr


class T(unittest.TestCase):
    def test_pack_inspect_and_old_export_untouched(self):
        rc, _ = sk("create", "demo-skill", stdin=GOOD)
        self.assertEqual(rc, 0)
        out = tempfile.mkdtemp(prefix="ava-packout-")
        rc, text = sk("pack", "demo-skill", out)
        self.assertEqual(rc, 0, text)
        zp = os.path.join(out, "demo-skill.zip")
        self.assertTrue(os.path.isfile(zp))
        rc, text = sk("inspect-pack", zp)
        self.assertEqual(rc, 0, text)
        self.assertIn("verdict : ok", text)
        # without a terminal, install-pack must refuse and install nothing
        rc, text = sk("install-pack", zp)
        self.assertEqual(rc, 1)
        self.assertIn("interactive", text)
        # the old command is still there
        rc, text = sk("export", os.path.join(out, "all.tar.gz"))
        self.assertEqual(rc, 0, text)

    def test_bad_inputs(self):
        rc, text = sk("pack", "no-such-skill")
        self.assertEqual(rc, 1)
        bad = os.path.join(tempfile.mkdtemp(prefix="ava-packbad-"), "x.zip")
        with open(bad, "w") as f:
            f.write("not a zip")
        rc, text = sk("inspect-pack", bad)
        self.assertEqual(rc, 1)
        self.assertIn("ERROR", text)


if __name__ == "__main__":
    unittest.main()
