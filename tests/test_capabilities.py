"""Tests for the read-only AVA Capability Registry."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

_TMP = tempfile.mkdtemp(prefix="ava-capabilities-")
os.environ["AVA_HOME"] = _TMP

from ava import config  # noqa: E402
from ava.core import capabilities as C  # noqa: E402


class TestCapabilities(unittest.TestCase):
    def setUp(self):
        config.HOME.mkdir(parents=True, exist_ok=True)
        config.CONFIG_FILE.write_text(json.dumps({
            "telegram": {"token": "test-token"},
            "channels": {
                "telegram": {
                    "enabled": True,
                    "owner_ids": ["123"]
                }
            }
        }))
        self.before = config.CONFIG_FILE.read_text()

    @patch.object(C, "_skills", return_value=[
        {"name": "sample-skill", "description": "test", "status": "present"}
    ])
    @patch.object(C, "_tools", return_value=[
        {"name": "sample-tool", "description": "test",
         "status": "present", "source": "builtin"}
    ])
    def test_snapshot_structure(self, mock_tools, mock_skills):
        data = C.snapshot()
        self.assertEqual(data["agent"], "AVA")
        self.assertEqual(data["developer"], "AlaminXLabs")
        self.assertEqual(data["summary"]["builtin_tools"], 1)
        self.assertEqual(data["summary"]["skills"], 1)
        self.assertEqual(data["tools"][0]["name"], "sample-tool")
        self.assertEqual(data["skills"][0]["name"], "sample-skill")

    @patch.object(C, "_skills", return_value=[])
    @patch.object(C, "_tools", return_value=[])
    def test_snapshot_is_json_serializable(self, mock_tools, mock_skills):
        data = C.snapshot()
        encoded = json.dumps(data)
        self.assertIn('"registry_version": "1.0"', encoded)

    @patch.object(C, "_skills", return_value=[])
    @patch.object(C, "_tools", return_value=[])
    def test_future_features_are_planned(self, mock_tools, mock_skills):
        data = C.snapshot()
        for name in (
            "subagents", "mcp_runtime", "plugin_lifecycle",
            "browser_automation", "heartbeat", "voice",
            "safe_update_rollback"
        ):
            self.assertEqual(data["capabilities"][name], "planned")

    @patch.object(C, "_skills", return_value=[])
    @patch.object(C, "_tools", return_value=[])
    def test_snapshot_never_writes_config(self, mock_tools, mock_skills):
        C.snapshot()
        self.assertEqual(config.CONFIG_FILE.read_text(), self.before)


if __name__ == "__main__":
    unittest.main()
