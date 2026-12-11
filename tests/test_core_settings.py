"""Phase 1 step 2 tests for ava.core.settings.
Run:  python -m unittest tests.test_core_settings -v
Uses a throw-away AVA_HOME; your real ~/.ava is never touched."""
import json
import os
import tempfile
import unittest

_TMP = tempfile.mkdtemp(prefix="ava-settings-")
os.environ["AVA_HOME"] = _TMP  # before import

from ava import config  # noqa: E402
from ava.core import settings as S  # noqa: E402

CFG = {
    "language": "bn",
    "openrouter": {"api_key": "sk-or-SECRET", "model": "m/free"},
    "providers": [
        {"name": "g", "type": "gemini", "api_key": "AIzaSECRET", "model": "gem"},
        {"name": "bad", "type": "openrouter", "api_key": "KEY123", "model": "KEY123"},
        {"name": "nomodel", "type": "groq", "api_key": "k", "model": ""},
    ],
    "security": {"audit_log": False},
}


class T(unittest.TestCase):
    def setUp(self):
        config.HOME.mkdir(parents=True, exist_ok=True)
        config.CONFIG_FILE.write_text(json.dumps(CFG))
        self.before = config.CONFIG_FILE.read_text()

    def test_mask(self):
        txt = json.dumps(S.redacted())
        for s in ("sk-or-SECRET", "AIzaSECRET", "KEY123"):
            self.assertNotIn(s, txt)
        self.assertIn("m/free", txt)

    def test_section_defaults_and_override(self):
        sec = S.section("security")
        self.assertFalse(sec["audit_log"])          # stored value wins
        self.assertTrue(sec["approve_new_tools"])   # default fills the gap
        self.assertEqual(S.section("research")["max_pages"], 5)

    def test_summary_has_no_keys(self):
        rows = S.provider_summary()
        self.assertEqual(rows[0], ("openrouter-main", "openrouter", "m/free"))
        self.assertNotIn("SECRET", json.dumps(rows))
        self.assertNotIn("KEY123", json.dumps(rows))

    def test_check_finds_problems(self):
        text = " | ".join(S.check())
        self.assertIn("equals its API key", text)
        self.assertIn("nomodel has no model", text)

    def test_never_writes(self):
        S.redacted(); S.section("core"); S.check(); S.provider_summary()
        self.assertEqual(config.CONFIG_FILE.read_text(), self.before)


if __name__ == "__main__":
    unittest.main()
