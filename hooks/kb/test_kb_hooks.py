#!/usr/bin/env python3
"""The hooks that tie a session to the user's KB. Run with `python3 -I -m unittest discover -s hooks/kb`."""

import os as _os
import tempfile as _tempfile

# No test reaches the user's embedding server or model: kulmine's cache points to an empty folder.
_CACHE = _tempfile.TemporaryDirectory()
_os.environ["KULMINE_CACHE"] = _CACHE.name

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent


class KbHooks(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.base = Path(self.folder.name)
        self.kb = self.base / "Notes"
        (self.kb / "Svelte" / "state").mkdir(parents=True)
        (self.kb / "Svelte" / "state" / "state.raw vs state.md").write_text(
            "---\nsummary: $state.raw skips deep reactivity.\n---\n`$state.raw` keeps a value without deep reactivity; reassign it to update.")
        (self.kb / "Svelte" / "Bindings.md").write_text("bind:value ties an input to a variable.")
        (self.kb / "Health").mkdir()
        (self.kb / "Health" / "Svelte state of mind.md").write_text("Private: state.raw and state in svelte.")
        (self.kb / ".kulmine").mkdir()
        (self.kb / ".kulmine" / "excluded.json").write_text('{"folders": ["Health"]}')

    def tearDown(self):
        self.folder.cleanup()

    def connect(self):
        (self.base / "config.json").write_text(json.dumps({"kb": str(self.kb)}))

    def run_hook(self, script: str, payload: dict) -> str:
        env = {**os.environ, "KULMINE_CONFIG_HOME": str(self.base)}
        env.pop("KULMINE_STYLE", None)
        return subprocess.run([sys.executable, "-I", str(HOOKS / script)], input=json.dumps(payload), env=env,
                              capture_output=True, text=True, check=True).stdout

    def test_a_message_gets_the_notes_on_its_subject(self):
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        self.assertEqual(self.run_hook("search_kb.py", prompt), "")
        self.connect()
        context = json.loads(self.run_hook("search_kb.py", prompt))["hookSpecificOutput"]["additionalContext"]
        self.assertIn(str(self.kb / "Svelte" / "state" / "state.raw vs state.md") + ": $state.raw skips deep reactivity.",
                      context)
        self.assertNotIn("Bindings.md", context)
        self.assertNotIn("Health", context)
        unrelated = {"hook_event_name": "UserPromptSubmit", "prompt": "fix the failing test"}
        self.assertEqual(self.run_hook("search_kb.py", unrelated), "")

    def test_a_connection_saved_under_the_old_key_still_works_and_moves_to_the_new_one(self):
        config = self.base / "config.json"
        config.write_text(json.dumps({"vault": str(self.kb), "vault_suggested": True}))
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        self.assertIn("state.raw vs state.md", self.run_hook("search_kb.py", prompt))
        subprocess.run([sys.executable, str(HOOKS.parents[1] / "app" / "kb.py"), "connect", str(self.kb)], check=True,
                       capture_output=True, env={**os.environ, "KULMINE_CONFIG_HOME": str(self.base)})
        self.assertEqual(json.loads(config.read_text()), {"kb": str(self.kb.resolve()), "kb_suggested": True})

    def test_a_message_of_one_word_gets_only_the_note_with_that_name(self):
        (self.kb / "Svelte" / "Continuous deploy.md").write_text("---\naliases: [CD, rilascio continuo]\n---\nShip each commit.")
        self.connect()
        for prompt in ("continuo", "ok continuo"):
            self.assertEqual(self.run_hook("search_kb.py", {"hook_event_name": "UserPromptSubmit", "prompt": prompt}), "")
        for prompt in ("CD?", "spiegami la CD", "bindings"):
            self.assertIn("Notes/Svelte/", self.run_hook("search_kb.py", {"hook_event_name": "UserPromptSubmit", "prompt": prompt}), prompt)

    def test_a_message_gets_the_agents_own_notes_apart_from_the_users(self):
        git_identity = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                        "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}

        def run_git(repository, *arguments):
            subprocess.run(["git", "-C", str(repository), *arguments], check=True, capture_output=True, env=git_identity)

        run_git(self.base, "init", "-q", "-b", "main", str(self.kb))
        run_git(self.kb, "add", "-A")
        run_git(self.kb, "commit", "-q", "-m", "Notes")
        agent_kb = self.base / "Notes-ai"
        run_git(self.kb, "worktree", "add", "-q", "-b", "ai", str(agent_kb), "main")
        (agent_kb / "Svelte" / "state" / "Raw state for big lists.md").write_text(
            "Use state.raw for a big list in svelte that you replace whole: deep state proxies every item.")
        run_git(agent_kb, "add", "-A")
        run_git(agent_kb, "commit", "-q", "-m", "Learn about raw state")
        self.connect()
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        context = json.loads(self.run_hook("search_kb.py", prompt))["hookSpecificOutput"]["additionalContext"]
        users_block, agents_block = context.split("\n\nYour own notes")
        self.assertIn(str(self.kb / "Svelte" / "state" / "state.raw vs state.md"), users_block)
        self.assertIn(str(agent_kb / "Svelte" / "state" / "Raw state for big lists.md"), agents_block)
        self.assertNotIn("state.raw vs state.md", agents_block)
        writing_the_copy = {"tool_name": "Write", "tool_input": {"file_path": str(agent_kb / "lessons" / "x.md")},
                            "cwd": str(self.base)}
        self.assertEqual(self.run_hook("deny_kb_writes.py", writing_the_copy), "")

    def test_a_message_gets_the_resources_of_the_narrowest_field(self):
        self.connect()
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        self.assertNotIn("0-resources", self.run_hook("search_kb.py", prompt))
        agent_kb = self.base / "Notes-ai"
        for note in (self.kb / "Svelte/0-resources.md", agent_kb / "Svelte/0-resources.md", self.kb / "Svelte/state/0-resources.md"):
            note.parent.mkdir(parents=True, exist_ok=True)
            note.write_text("| Resource | Use | Phase |")
            context = json.loads(self.run_hook("search_kb.py", prompt))["hookSpecificOutput"]["additionalContext"]
            self.assertTrue(context.endswith(f"- {note}"), context)
        note.write_text("| state.raw | the difference from state in svelte | state |")
        context = json.loads(self.run_hook("search_kb.py", prompt))["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(context.count(str(note)), 1, context)
        unrelated = {"hook_event_name": "UserPromptSubmit", "prompt": "fix the failing test"}
        self.assertEqual(self.run_hook("search_kb.py", unrelated), "")

    def test_changes_to_the_kbs_history_are_denied(self):
        self.connect()
        agent_kb = self.base / "Notes-ai"
        denied_commands = [f"git -C '{self.kb}' commit -am 'Fix links'", f"cd '{self.kb}' && git reset --hard",
                           f"NOTES='{self.kb}'; cd \"$NOTES\" && git commit -am 'Fix links'",
                           "bin/kulmine kb ids", "cd /tmp && kulmine kb ids",
                           f"git -C '{agent_kb}' update-ref refs/heads/main ai",
                           f"git -C '{agent_kb}' update-ref -m '- Move it' refs/heads/main ai",
                           f"git -C '{agent_kb}' update-ref -d refs/heads/main",
                           f"git -C '{agent_kb}' update-ref main refs/kulmine/maintenance",
                           f"git -C '{agent_kb}' update-ref refs/kulmine/user-snapshot ai",
                           f"echo 'update refs/heads/main ai' | git -C '{agent_kb}' update-ref --stdin",
                           f"git -C '{agent_kb}' update-ref refs/kulmine/maintenance ai && git -C '{agent_kb}' update-ref refs/heads/main ai",
                           f"git -C '{agent_kb}' push . ai:main", f"git -C '{agent_kb}' branch -f main ai"]
        for command in denied_commands:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.base)}
            decision = json.loads(self.run_hook("deny_kb_writes.py", payload))["hookSpecificOutput"]
            self.assertEqual(decision["permissionDecision"], "deny", command)
        allowed_commands = [f"git -C '{self.kb}' log --oneline", f"git -C '{agent_kb}' commit -am 'Fix links'",
                            f"cd '{self.kb}' && git status", "kulmine kb ai path",
                            f"(cd '{self.kb}' && git status) && git commit -am 'Fix the page'",
                            f"git -C '{agent_kb}' update-ref refs/kulmine/maintenance ai",
                            f"git -C '{self.kb}' update-ref refs/kulmine/maintenance ai",
                            f"git -C '{agent_kb}' update-ref -m 'Checked' refs/kulmine/maintenance 1f2e3d4 0a1b2c3",
                            f"git -C '{agent_kb}' update-ref -d refs/kulmine/maintenance",
                            f"git -C '{agent_kb}' update-ref refs/heads/ai 1f2e3d4",
                            f"git -C '{agent_kb}' branch --list", f"git -C '{agent_kb}' mv a.md b.md"]
        for command in allowed_commands:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.base)}
            self.assertEqual(self.run_hook("deny_kb_writes.py", payload), "", command)

    def test_writes_into_the_kb_are_denied(self):
        note = self.kb / "Svelte" / "Bindings.md"
        calls = [("Write", {"file_path": str(note)}), ("Edit", {"file_path": str(note)}),
                 ("Bash", {"command": f"echo hi > '{note}'"}), ("Bash", {"command": f"mv '{note}' /tmp/x.md"}),
                 ("Bash", {"command": f"cd '{note.parent}' && echo hi > Runes.md"})]
        for tool_name, tool_input in calls:
            payload = {"tool_name": tool_name, "tool_input": tool_input, "cwd": str(self.base)}
            self.assertEqual(self.run_hook("deny_kb_writes.py", payload), "")
        self.connect()
        for tool_name, tool_input in calls:
            payload = {"tool_name": tool_name, "tool_input": tool_input, "cwd": str(self.base)}
            decision = json.loads(self.run_hook("deny_kb_writes.py", payload))["hookSpecificOutput"]
            self.assertEqual(decision["permissionDecision"], "deny", tool_input)
        elsewhere = {"tool_name": "Write", "tool_input": {"file_path": str(self.base / "a.md")}, "cwd": str(self.base)}
        self.assertEqual(self.run_hook("deny_kb_writes.py", elsewhere), "")
        reading = {"tool_name": "Bash", "tool_input": {"command": f"cat '{note}'"}, "cwd": str(self.base)}
        self.assertEqual(self.run_hook("deny_kb_writes.py", reading), "")

    def test_the_connect_suggestion_shows_once_and_never_with_a_kb(self):
        start = {"hook_event_name": "SessionStart"}
        self.assertIn("kulmine kb connect", json.loads(self.run_hook("suggest_kb.py", start))["systemMessage"])
        self.assertEqual(self.run_hook("suggest_kb.py", start), "")
        (self.base / "config.json").unlink()
        self.connect()
        self.assertEqual(self.run_hook("suggest_kb.py", start), "")

    def test_a_self_improvement_page_without_terms_is_sent_back(self):
        page = self.base / ".kulmine" / "pages" / "self-improvement" / "state.html"
        page.parent.mkdir(parents=True)
        page.write_text("<h1>State</h1>")
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(page)}}
        self.assertEqual(self.run_hook("require_page_terms.py", payload), "")
        self.connect()
        reason = json.loads(self.run_hook("require_page_terms.py", payload))["reason"]
        self.assertIn("kulmine-terms", reason)
        page_under_the_former_name = self.base / ".kulmine" / "pages" / "domain-expansion" / "state.html"
        page_under_the_former_name.parent.mkdir(parents=True)
        page_under_the_former_name.write_text("<h1>State</h1>")
        self.assertIn("kulmine-terms", self.run_hook(
            "require_page_terms.py", {"tool_input": {"file_path": str(page_under_the_former_name)}}))
        page.write_text('<script type="application/json" id="kulmine-terms">[]</script><script src="/terms.js"></script>')
        self.assertEqual(self.run_hook("require_page_terms.py", payload), "")
        terms = [{"name": "Kelly", "note": "Bet $f = p - q/b$ of the bankroll."},
                 {"name": "Beta", "note": "The slope \\(\\beta\\) of the regression."}]
        page.write_text(f'<script type="application/json" id="kulmine-terms">{json.dumps(terms)}</script>'
                        '<script src="/terms.js"></script>')
        reason = json.loads(self.run_hook("require_page_terms.py", payload))["reason"]
        self.assertIn("Beta", reason)
        self.assertNotIn("Kelly", reason)
        other = self.base / ".kulmine" / "pages" / "plan" / "x.html"
        other.parent.mkdir(parents=True)
        other.write_text("<h1>Plan</h1>")
        self.assertEqual(self.run_hook("require_page_terms.py", {"tool_input": {"file_path": str(other)}}), "")


if __name__ == "__main__":
    unittest.main()
