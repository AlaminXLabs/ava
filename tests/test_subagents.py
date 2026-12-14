"""Tests for isolated and restricted AVA subagents."""

import unittest
from unittest.mock import patch

from ava.core.subagents import SubagentRunner


class FakeTool:
    @staticmethod
    def check(args):
        return "safe", "read-only"

    @staticmethod
    def run(args, cwd=None):
        return "FAKE_OK"


class TestSubagentRunner(unittest.TestCase):

    def setUp(self):
        self.runner = SubagentRunner(
            "test-key", "test-model",
            chat_fn=lambda messages: "Research complete."
        )

    def test_plain_answer(self):
        self.assertEqual(
            self.runner.run("Research something"),
            "Research complete."
        )

    def test_empty_task(self):
        self.assertIn("empty", self.runner.run(""))

    def test_shell_is_denied(self):
        result = self.runner._call_tool(
            "shell", {"command": "echo unsafe"}
        )
        self.assertIn("DENIED", result)

    def test_file_write_is_denied(self):
        result = self.runner._call_tool(
            "files", {"action": "write", "path": "test.txt"}
        )
        self.assertIn("DENIED", result)

    def test_file_restore_is_denied(self):
        result = self.runner._call_tool(
            "files", {"action": "restore", "id": "1"}
        )
        self.assertIn("DENIED", result)

    def test_unknown_tool_is_denied(self):
        result = self.runner._call_tool(
            "memory", {"action": "remember", "text": "test"}
        )
        self.assertIn("DENIED", result)

    def test_web_search_allowed(self):
        with patch("ava.core.subagents.tools.REGISTRY.get",
                   return_value=FakeTool()):
            result = self.runner._call_tool(
                "web", {"action": "search", "query": "test"}
            )
        self.assertEqual(result, "FAKE_OK")

    def test_step_limit_capped(self):
        runner = SubagentRunner(
            "k", "m", chat_fn=lambda messages:
            '<tool>{"name":"shell","args":{"command":"unsafe"}}</tool>',
            max_steps=999
        )
        self.assertEqual(runner.max_steps, 5)

    def test_history_isolated(self):
        self.runner.run("First task")
        first = list(self.runner.history)
        self.runner.run("Second task")
        self.assertNotEqual(first, self.runner.history)
        self.assertEqual(
            self.runner.history[0]["content"], "Second task"
        )


if __name__ == "__main__":
    unittest.main()
