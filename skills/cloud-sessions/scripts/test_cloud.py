"""`kulmine cloud`: the setup script, the instructions for the cloud sessions and the walk through the form. Run with
`python3 -I -m unittest discover -p 'test_*.py'` in this folder."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud  # noqa: E402

APP = {"client_id": "the-id", "client_secret": "the-secret", "access_token": "the-token", "expires_at": 0}
PERSONAL_KEY = "lin_api_key"


class ProjectTest(unittest.TestCase):
    """A project on GitHub, with kulmine vendored, Linear connected and its configuration outside git."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve() / "shop"
        (self.root / "vendor/kulmine").mkdir(parents=True)
        self.write(".kulmine/config.json", {"tracker": {"kind": "linear", "team": "ENG", "workspace": "acme"},
                                            "settings": {"verification": "off"}})
        self.write(".mcp.json", {"mcpServers": {}})
        self.git("init", "-q")
        self.git("remote", "add", "origin", "git@github.com:you/shop.git")
        self.connect_linear(APP)
        connected_kb = mock.patch.object(cloud.kb, "connected", return_value=None)
        connected_kb.start()
        self.addCleanup(connected_kb.stop)

    def write(self, file: str, content: dict) -> None:
        (self.root / file).parent.mkdir(parents=True, exist_ok=True)
        (self.root / file).write_text(json.dumps(content), encoding="utf-8")

    def git(self, *arguments: str) -> None:
        subprocess.run(["git", "-C", str(self.root), *arguments], check=True, capture_output=True)

    def connect_linear(self, credential: str | dict) -> None:
        stored = mock.patch.object(cloud.linear, "stored_keys", return_value={"acme": credential})
        stored.start()
        self.addCleanup(stored.stop)


class InstructionsTest(ProjectTest):
    def run_script(self, script: str) -> Path:
        """Run a setup script as the cloud does, from the folder that holds the clone, with HOME set to a folder of the
        test. Returns the folder that holds the clone."""
        parent = self.root.parent
        subprocess.run(["bash", "-c", script], cwd=parent, check=True,
                       env={"HOME": str(parent / "home"), "PATH": "/usr/bin:/bin"})
        return parent

    def test_the_script_writes_the_files_git_leaves_out_above_the_clone(self) -> None:
        parent = self.run_script(cloud.setup_script(cloud.read_project(self.root)))
        config = json.loads((parent / ".kulmine/config.json").read_text())
        self.assertEqual(config, {"tracker": {"kind": "linear", "team": "ENG", "workspace": "acme"}})
        servers = json.loads((parent / ".mcp.json").read_text())["mcpServers"]
        self.assertEqual(servers, {"linear-acme": {"type": "http", "url": "https://mcp.linear.app/mcp"}})
        self.assertFalse((parent / "home/.claude").exists())

    def test_a_project_with_its_files_in_git_needs_no_script(self) -> None:
        self.git("add", ".mcp.json", ".kulmine/config.json")
        project = cloud.read_project(self.root)
        self.assertEqual(cloud.setup_script(project), "")
        self.assertIn("no setup script", cloud.brief(project, "it"))

    def test_kulmine_itself_loads_from_its_clone(self) -> None:
        self.write(".claude-plugin/plugin.json", {"name": "kulmine"})
        self.git("add", ".")
        parent = self.run_script(cloud.setup_script(cloud.read_project(self.root)))
        self.assertEqual((parent / "home/.claude/skills/kulmine").resolve(), self.root)

    def test_the_check_asks_for_the_kb_only_when_the_sessions_get_it(self) -> None:
        project = cloud.read_project(self.root)
        self.assertNotIn("Knowledge base", cloud.test_brief(project, "en"))
        with mock.patch.object(cloud, "connected_kb_repository", return_value="you/notes"):
            # The setup script writes the configuration, so it names the connected KB.
            self.assertIn("you/notes", cloud.setup_script(project))
            self.assertIn("you/notes", cloud.test_brief(project, "en"))
            self.assertEqual(cloud.missing_kb_note(project), "")
            self.git("add", ".mcp.json", ".kulmine/config.json")
            self.assertNotIn("Knowledge base", cloud.test_brief(project, "en"))
            self.assertIn("you/notes", cloud.missing_kb_note(project))
            project_with_kb = project._replace(config={"kb": {"repository": "you/other"}})
            self.assertIn("you/other", cloud.test_brief(project_with_kb, "en"))
            self.assertEqual(cloud.missing_kb_note(project_with_kb), "")

    def test_a_project_without_linear_gets_kulmine_alone(self) -> None:
        self.write(".kulmine/config.json", {"language": "it"})
        project = cloud.read_project(self.root)
        self.assertIn("Add no credential", cloud.brief(project, "en"))
        self.assertNotIn("Linear", cloud.test_brief(project, "en"))
        self.assertFalse((self.run_script(cloud.setup_script(project)) / ".mcp.json").exists())
        with self.assertRaisesRegex(cloud.NotReady, "needs no credential"):
            cloud.steps(project)

    def test_the_instructions_fit_the_credential_and_never_hold_it(self) -> None:
        for credential, credential_step in ((APP, "Leave the Linear credential out"), (PERSONAL_KEY, "request_credential")):
            with self.subTest(credential_step):
                self.connect_linear(credential)
                project = cloud.read_project(self.root)
                instructions = cloud.brief(project, "it") + cloud.test_brief(project, "it")
                self.assertIn(credential_step, instructions)
                self.assertIn("in the language `it`", instructions)
                for secret in ("the-id", "the-secret", "the-token", PERSONAL_KEY):
                    self.assertNotIn(secret, instructions)

    def test_names_each_missing_item(self) -> None:
        (self.root / "vendor/kulmine").rmdir()
        with self.assertRaisesRegex(cloud.NotReady, "vendor/kulmine"):
            cloud.read_project(self.root)
        (self.root / "vendor/kulmine").mkdir()
        self.connect_linear("")
        with self.assertRaisesRegex(cloud.NotReady, "kulmine linear"):
            cloud.read_project(self.root)
        self.git("remote", "remove", "origin")
        with self.assertRaisesRegex(cloud.NotReady, "GitHub"):
            cloud.read_project(self.root)


class WalkTest(ProjectTest):
    def walk(self, interrupted_step: str = "") -> tuple[str, list[str]]:
        """The text on the terminal and each text put on the clipboard. Ctrl-C arrives at the prompt containing
        `interrupted_step`."""
        terminal_output, clipboard_texts = io.StringIO(), []

        def press_enter(prompt: str) -> str:
            print(prompt, file=terminal_output)
            if interrupted_step and interrupted_step in prompt:
                raise KeyboardInterrupt
            return ""

        with mock.patch("builtins.input", press_enter), mock.patch.object(cloud, "copy", clipboard_texts.append), \
                mock.patch.object(cloud.webbrowser, "open"), mock.patch.object(cloud.sys, "stdin") as terminal, \
                contextlib.redirect_stdout(terminal_output), contextlib.suppress(KeyboardInterrupt):
            terminal.isatty.return_value = True
            cloud.walk(cloud.read_project(self.root))
        return terminal_output.getvalue(), clipboard_texts

    def test_an_app_fills_in_every_field_and_the_secret_stays_hidden(self) -> None:
        terminal_output, clipboard_texts = self.walk()
        self.assertEqual(clipboard_texts, ["", "the-id", "the-secret", "", "https://api.linear.app/oauth/token", "read,write",
                                           "mcp.linear.app"])
        self.assertNotIn("the-secret", terminal_output)
        self.assertNotIn("the-token", terminal_output)

    def test_a_personal_key_takes_one_field(self) -> None:
        self.connect_linear(PERSONAL_KEY)
        terminal_output, clipboard_texts = self.walk()
        self.assertEqual(clipboard_texts, ["", PERSONAL_KEY, ""])
        self.assertNotIn(PERSONAL_KEY, terminal_output)

    def test_a_stop_at_the_secret_empties_the_clipboard(self) -> None:
        _, clipboard_texts = self.walk(interrupted_step="Client secret")
        self.assertEqual(clipboard_texts[-1], "")

    def test_refuses_to_run_without_a_terminal(self) -> None:
        with mock.patch.object(cloud.sys, "stdin", io.StringIO()), self.assertRaisesRegex(cloud.NotReady, "terminal"):
            cloud.walk(cloud.read_project(self.root))


if __name__ == "__main__":
    unittest.main()
