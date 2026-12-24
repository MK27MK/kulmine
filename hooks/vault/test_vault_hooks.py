#!/usr/bin/env python3
"""The hooks that tie a session to the user's Obsidian vault. Run with `python3 -I -m unittest discover -s hooks/vault`."""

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


class VaultHooks(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.base = Path(self.folder.name)
        self.vault = self.base / "Notes"
        (self.vault / "Svelte" / "state").mkdir(parents=True)
        (self.vault / "Svelte" / "state" / "state.raw vs state.md").write_text(
            "---\nsummary: $state.raw skips deep reactivity.\n---\n`$state.raw` keeps a value without deep reactivity; reassign it to update.")
        (self.vault / "Svelte" / "Bindings.md").write_text("bind:value ties an input to a variable.")
        (self.vault / "Health").mkdir()
        (self.vault / "Health" / "Svelte state of mind.md").write_text("Private: state.raw and state in svelte.")
        (self.vault / ".kulmine").mkdir()
        (self.vault / ".kulmine" / "excluded.json").write_text('{"folders": ["Health"]}')

    def tearDown(self):
        self.folder.cleanup()

    def connect(self):
        (self.base / "config.json").write_text(json.dumps({"vault": str(self.vault)}))

    def run_hook(self, script: str, payload: dict) -> str:
        env = {**os.environ, "KULMINE_CONFIG_HOME": str(self.base)}
        env.pop("KULMINE_STYLE", None)
        return subprocess.run([sys.executable, "-I", str(HOOKS / script)], input=json.dumps(payload), env=env,
                              capture_output=True, text=True, check=True).stdout

    def test_a_message_gets_the_notes_on_its_subject(self):
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        self.assertEqual(self.run_hook("find_vault_notes.py", prompt), "")
        self.connect()
        context = json.loads(self.run_hook("find_vault_notes.py", prompt))["hookSpecificOutput"]["additionalContext"]
        self.assertIn(str(self.vault / "Svelte" / "state" / "state.raw vs state.md") + ": $state.raw skips deep reactivity.",
                      context)
        self.assertNotIn("Bindings.md", context)
        self.assertNotIn("Health", context)
        unrelated = {"hook_event_name": "UserPromptSubmit", "prompt": "fix the failing test"}
        self.assertEqual(self.run_hook("find_vault_notes.py", unrelated), "")

    def test_a_message_of_one_word_gets_only_the_note_with_that_name(self):
        (self.vault / "Svelte" / "Continuous deploy.md").write_text("---\naliases: [CD, rilascio continuo]\n---\nShip each commit.")
        self.connect()
        for prompt in ("continuo", "ok continuo"):
            self.assertEqual(self.run_hook("find_vault_notes.py", {"hook_event_name": "UserPromptSubmit", "prompt": prompt}), "")
        for prompt in ("CD?", "spiegami la CD", "bindings"):
            self.assertIn("Notes/Svelte/", self.run_hook("find_vault_notes.py", {"hook_event_name": "UserPromptSubmit", "prompt": prompt}), prompt)

    def test_a_message_gets_the_agents_own_notes_apart_from_the_users(self):
        git_identity = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                        "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}

        def run_git(repository, *arguments):
            subprocess.run(["git", "-C", str(repository), *arguments], check=True, capture_output=True, env=git_identity)

        run_git(self.base, "init", "-q", "-b", "main", str(self.vault))
        run_git(self.vault, "add", "-A")
        run_git(self.vault, "commit", "-q", "-m", "Notes")
        agent_vault = self.base / "Notes-ai"
        run_git(self.vault, "worktree", "add", "-q", "-b", "ai", str(agent_vault), "main")
        (agent_vault / "Svelte" / "state" / "Raw state for big lists.md").write_text(
            "Use state.raw for a big list in svelte that you replace whole: deep state proxies every item.")
        run_git(agent_vault, "add", "-A")
        run_git(agent_vault, "commit", "-q", "-m", "Learn about raw state")
        self.connect()
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        context = json.loads(self.run_hook("find_vault_notes.py", prompt))["hookSpecificOutput"]["additionalContext"]
        users_block, agents_block = context.split("\n\nYour own notes")
        self.assertIn(str(self.vault / "Svelte" / "state" / "state.raw vs state.md"), users_block)
        self.assertIn(str(agent_vault / "Svelte" / "state" / "Raw state for big lists.md"), agents_block)
        self.assertNotIn("state.raw vs state.md", agents_block)
        writing_the_copy = {"tool_name": "Write", "tool_input": {"file_path": str(agent_vault / "lessons" / "x.md")},
                            "cwd": str(self.base)}
        self.assertEqual(self.run_hook("deny_vault_writes.py", writing_the_copy), "")

    def test_every_session_gets_the_agents_profile_of_the_user(self):
        git_identity = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                        "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}

        def run_git(repository, *arguments):
            subprocess.run(["git", "-C", str(repository), *arguments], check=True, capture_output=True, env=git_identity)

        start = {"hook_event_name": "SessionStart"}
        self.assertEqual(self.run_hook("inject_profile.py", start), "")
        self.connect()
        self.assertEqual(self.run_hook("inject_profile.py", start), "")
        run_git(self.base, "init", "-q", "-b", "main", str(self.vault))
        run_git(self.vault, "add", "-A")
        run_git(self.vault, "commit", "-q", "-m", "Notes")
        self.connect()
        missing = json.loads(self.run_hook("inject_profile.py", start))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("no profile of the user yet", missing)
        agent_vault = self.base / "Notes-ai"
        run_git(self.vault, "worktree", "add", "-q", "-b", "ai", str(agent_vault), "main")
        (agent_vault / "Me").mkdir()
        (agent_vault / "Me" / "How Mattia writes.md").write_text(
            "---\nkulmine: profile\n---\nShort Italian sentences. Svelte: knows runes, not snippets.")
        (agent_vault / "Me" / "Mentions the field.md").write_text("The profile uses `kulmine: profile` in its frontmatter.")
        run_git(agent_vault, "add", "-A")
        run_git(agent_vault, "commit", "-q", "-m", "Profile")
        for event in ("SessionStart", "SubagentStart"):
            output = json.loads(self.run_hook("inject_profile.py", {"hook_event_name": event}))["hookSpecificOutput"]
            self.assertEqual(output["hookEventName"], event)
            self.assertIn("Svelte: knows runes, not snippets.", output["additionalContext"])
            self.assertIn("Me/How Mattia writes.md", output["additionalContext"])
            self.assertNotIn("Mentions the field", output["additionalContext"])
            self.assertNotIn("kulmine: profile\n", output["additionalContext"])

    def test_changes_to_the_vaults_history_are_denied(self):
        self.connect()
        agent_vault = self.base / "Notes-ai"
        denied_commands = [f"git -C '{self.vault}' commit -am 'Fix links'", f"cd '{self.vault}' && git reset --hard",
                           f"NOTES='{self.vault}'; cd \"$NOTES\" && git commit -am 'Fix links'",
                           "bin/kulmine vault ai merge ai abc123", "kulmine vault ai revert abc123",
                           f"git -C '{agent_vault}' update-ref refs/heads/main ai",
                           f"git -C '{agent_vault}' push . ai:main", f"git -C '{agent_vault}' branch -f main ai"]
        for command in denied_commands:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.base)}
            decision = json.loads(self.run_hook("deny_vault_writes.py", payload))["hookSpecificOutput"]
            self.assertEqual(decision["permissionDecision"], "deny", command)
        allowed_commands = [f"git -C '{self.vault}' log --oneline", f"git -C '{agent_vault}' commit -am 'Fix links'",
                            f"cd '{self.vault}' && git status", "kulmine vault ai path",
                            f"(cd '{self.vault}' && git status) && git commit -am 'Fix the page'",
                            f"git -C '{agent_vault}' branch --list", f"git -C '{agent_vault}' mv a.md b.md"]
        for command in allowed_commands:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.base)}
            self.assertEqual(self.run_hook("deny_vault_writes.py", payload), "", command)

    def test_writes_into_the_vault_are_denied(self):
        note = self.vault / "Svelte" / "Bindings.md"
        calls = [("Write", {"file_path": str(note)}), ("Edit", {"file_path": str(note)}),
                 ("Bash", {"command": f"echo hi > '{note}'"}), ("Bash", {"command": f"mv '{note}' /tmp/x.md"}),
                 ("Bash", {"command": f"cd '{note.parent}' && echo hi > Runes.md"})]
        for tool_name, tool_input in calls:
            payload = {"tool_name": tool_name, "tool_input": tool_input, "cwd": str(self.base)}
            self.assertEqual(self.run_hook("deny_vault_writes.py", payload), "")
        self.connect()
        for tool_name, tool_input in calls:
            payload = {"tool_name": tool_name, "tool_input": tool_input, "cwd": str(self.base)}
            decision = json.loads(self.run_hook("deny_vault_writes.py", payload))["hookSpecificOutput"]
            self.assertEqual(decision["permissionDecision"], "deny", tool_input)
        elsewhere = {"tool_name": "Write", "tool_input": {"file_path": str(self.base / "a.md")}, "cwd": str(self.base)}
        self.assertEqual(self.run_hook("deny_vault_writes.py", elsewhere), "")
        reading = {"tool_name": "Bash", "tool_input": {"command": f"cat '{note}'"}, "cwd": str(self.base)}
        self.assertEqual(self.run_hook("deny_vault_writes.py", reading), "")

    def test_the_connect_suggestion_shows_once_and_never_with_a_vault(self):
        start = {"hook_event_name": "SessionStart"}
        self.assertIn("kulmine vault connect", json.loads(self.run_hook("suggest_vault_connect.py", start))["systemMessage"])
        self.assertEqual(self.run_hook("suggest_vault_connect.py", start), "")
        (self.base / "config.json").unlink()
        self.connect()
        self.assertEqual(self.run_hook("suggest_vault_connect.py", start), "")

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
