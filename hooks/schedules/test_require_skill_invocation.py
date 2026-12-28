"""The hook that keeps the prompt of a scheduled task to a skill's invocation. Run with
`python3 -I -m unittest discover -s hooks/schedules`."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1]
CREATE = "mcp__scheduled-tasks__create_scheduled_task"
UPDATE = "mcp__scheduled-tasks__update_scheduled_task"


def is_denied(tool_name: str, tool_input: dict) -> bool:
    hook_run = subprocess.run([sys.executable, str(HERE / "require_skill_invocation.py")], capture_output=True,
                              encoding="utf-8", input=json.dumps({"tool_name": tool_name, "tool_input": tool_input}), check=True)
    return bool(hook_run.stdout) and json.loads(hook_run.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def cloud_body(prompt: str) -> dict:
    return {"job_config": {"ccr": {"events": [{"data": {"message": {"role": "user", "content": prompt}}}]}}}


class RequireSkillInvocation(unittest.TestCase):
    def test_a_skill_with_or_without_arguments_passes(self):
        for prompt in ("/tidy", "/shop:tidy", "/shop:tidy /home/ada/shop", "/shop:tidy \"/home/ada/my shop\" 3\n"):
            with self.subTest(prompt=prompt):
                self.assertFalse(is_denied(CREATE, {"prompt": prompt}))

    def test_any_other_text_is_denied(self):
        for prompt in ("Tidy the shop", "/shop:tidy\n\nWrite in Italian.", "Run /shop:tidy", "/home/ada/shop", ""):
            with self.subTest(prompt=prompt):
                self.assertTrue(is_denied(CREATE, {"prompt": prompt}))
                self.assertTrue(is_denied(UPDATE, {"taskId": "tidy", "prompt": prompt}))

    def test_an_update_that_keeps_the_prompt_passes(self):
        self.assertFalse(is_denied(UPDATE, {"taskId": "tidy", "enabled": False}))

    def test_a_cloud_task_follows_the_same_rule(self):
        self.assertTrue(is_denied("RemoteTrigger", {"action": "create", "body": cloud_body("Tidy the shop")}))
        self.assertFalse(is_denied("RemoteTrigger", {"action": "create", "body": cloud_body("/shop:tidy")}))
        self.assertFalse(is_denied("RemoteTrigger", {"action": "list"}))

    def test_the_matcher_covers_every_tool(self):
        pre_tool_use_hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
        matcher = next(hook["matcher"] for hook in pre_tool_use_hooks if "require_skill_invocation" in hook["hooks"][0]["command"])
        for tool in (CREATE, UPDATE, "RemoteTrigger"):
            self.assertRegex(tool, matcher)
        self.assertIsNone(re.search(matcher, "mcp__scheduled-tasks__list_scheduled_tasks"))


if __name__ == "__main__":
    unittest.main()
