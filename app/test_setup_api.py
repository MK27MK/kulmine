"""The routes that set up kulmine, on a running web app with a throwaway project and computer. Run with
`python3 -m unittest`."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import setup  # noqa: E402
import setup_api  # noqa: E402

import approvals  # noqa: E402
import desktop  # noqa: E402
import linear  # noqa: E402
import linear_headers  # noqa: E402
import personal_data  # noqa: E402
import privacy  # noqa: E402
import settings  # noqa: E402
from test_webapp import AppCase  # noqa: E402

SECRET = "lin_api_a-secret"
TEAM_BY_KEY = {"SHOP": "Shop", "OPS": "Operations"}


class SetupCase(AppCase):
    def setUp(self) -> None:
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        for patch in (mock.patch.object(linear_headers, "KEYS", self.home / "linear.json"),
                      mock.patch.object(personal_data, "WORDS_FILE", self.home / "private-words.txt"),
                      mock.patch.object(personal_data, "DECLINED_FILE", self.home / "declined-words.txt"),
                      mock.patch.object(desktop, "APPLICATIONS", (self.home,)),
                      mock.patch.object(setup_api.SetupRoutes, "change_by_id", {}),
                      mock.patch.object(setup_api.SetupRoutes, "pending_access", None),
                      mock.patch.object(setup_api.SetupRoutes, "desktop_install", setup_api.DesktopInstall()),
                      mock.patch.object(linear, "access_with_key", side_effect=self.access),
                      mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.home / "claude"), "CLAUDE_CODE_REMOTE": "",
                                                   "CLAUDE_CODE_ENTRYPOINT": "cli"})):
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def access(key: str) -> linear.Access:
        """Linear's answer to a key: the workspace is the word before its dash."""
        if not key.startswith("lin_api_"):
            raise ValueError("Linear refused the key (401): check that you copied the whole key")
        return linear.Access(key, "acme" if key == SECRET else "other", TEAM_BY_KEY)

    def state(self) -> dict:
        status, state_json = self.get("/api/setup")
        self.assertEqual(status, 200, state_json)
        return json.loads(state_json)

    def change(self, path: str, **form: object) -> dict:
        status, answer = self.post(f"/api/setup/{path}", form)
        self.assertEqual(status, 200, answer)
        return answer

    def refusal(self, path: str, **form: object) -> str:
        status, answer = self.post(f"/api/setup/{path}", form)
        self.assertEqual(status, 400, answer)
        return answer["error"]

    def status_of(self, key: str) -> str:
        return next(part["status"] for part in self.state()["parts"] if part["key"] == key)

    def config(self) -> dict:
        return settings.read_config(self.root)


class State(SetupCase):
    def test_the_screen_reads_the_list_of_the_terminal(self) -> None:
        state, snapshot = self.state(), setup.snapshot(setup.Project(self.root))
        self.assertEqual([(part["key"], part["status"]) for part in state["parts"]],
                         [(part["key"], part["status"]) for part in snapshot["parts"]])
        self.assertEqual(state["next"]["key"], snapshot["next"]["key"])

    def test_a_request_opens_a_new_session_with_its_prompt_filled(self) -> None:
        prompt = urllib.parse.quote("/kulmine:config project", safe="")
        folder = urllib.parse.quote(str(self.root), safe="")
        for entrypoint, is_app_there, link in (
                ("cli", True, f"claude-cli://open?q={prompt}&cwd={folder}"),
                ("claude-desktop", True, f"claude://code/new?q={prompt}&folder={folder}"),
                ("", True, f"claude://code/new?q={prompt}&folder={folder}"),
                ("", False, f"claude-cli://open?q={prompt}&cwd={folder}")):
            claude_app = self.home if is_app_there else self.home / "Claude.app"
            with self.subTest(entrypoint=entrypoint, is_app_there=is_app_there), \
                    mock.patch.object(setup_api, "CLAUDE_APP", claude_app), \
                    mock.patch.dict(os.environ, {"CLAUDE_CODE_ENTRYPOINT": entrypoint}):
                self.assertEqual(self.state()["next"]["action"]["link"], link)

    def test_the_approvals_wait_for_a_commit_beside_the_files_of_the_forms(self) -> None:
        self.assertEqual(self.state()["uncommitted"]["files"], [])
        approvals_file = self.root / ".kulmine" / approvals.STORE
        approvals_file.parent.mkdir(exist_ok=True)
        approvals_file.write_text('{"files": {}}')
        self.assertEqual(self.state()["uncommitted"]["files"], [".kulmine/approvals.json"])

    def test_a_page_of_another_site_changes_nothing(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as refusal:
            urllib.request.urlopen(f"{self.url}/api/setup/skip", json.dumps({"name": "kb", "is_skipped": True}).encode())
        self.assertEqual(refusal.exception.code, 403)
        refusal.exception.close()
        self.assertEqual(self.status_of("kb"), setup.MISSING)


class Changes(SetupCase):
    def test_a_skipped_step_comes_back_with_undo(self) -> None:
        state_after_skip = self.change("skip", name="project", is_skipped=True)
        self.assertEqual(state_after_skip["next"]["key"], "kb")
        # The project has no interface, so the step leaves the design rules out.
        self.assertEqual(self.config()["setup"]["skipped"], ["product", "verify"])
        state_after_undo = self.change("restore", change=state_after_skip["change"])
        self.assertEqual((state_after_undo["next"]["key"], self.config()), ("project", {}))
        self.assertEqual(self.change("restore", change=state_after_undo["change"])["next"]["key"], "kb")

    def test_an_undo_keeps_a_file_another_program_wrote_since(self) -> None:
        change_id = self.change("skip", name="kb", is_skipped=True)["change"]
        setup.kb.save_config({"backup_minutes": 10})
        self.assertIn("Another program", self.refusal("restore", change=change_id))
        self.assertEqual(setup.kb.read_config(), {"backup_minutes": 10})
        self.assertIn("restarted", self.refusal("restore", change="gone"))

    def test_the_languages_leave_the_file_when_they_are_the_default_ones(self) -> None:
        settings.write_config(self.root, {"settings": {"context": "off"}})
        answer = self.change("languages", tracker="it", work="en", chat="adaptive")
        self.assertEqual(self.config(), {"settings": {"context": "off"}, "language": {"tracker": "it"}})
        self.assertEqual(answer["languages"]["chosen"], {"tracker": "it", "work": "en", "chat": "adaptive"})
        self.change("languages", tracker="en", work="en", chat="adaptive")
        self.assertEqual(self.config(), {"settings": {"context": "off"}})

    def test_a_choice_taken_back_leaves_nothing_to_commit(self) -> None:
        self.change("skip", name="product", is_skipped=True)
        self.assertEqual(self.change("skip", name="product", is_skipped=False)["uncommitted"]["files"], [])

    def test_the_private_names_refuse_a_name_the_check_would_never_find(self) -> None:
        self.assertIn('3 characters or more besides spaces and dashes: "HP"', self.refusal("private-words", typed=["Acme", "HP"]))
        self.assertIn('letters or digits: "----"', self.refusal("private-words", typed=["----"]))
        self.assertIn('one name at a time, without separators or notes: "Acme; Borealis"', self.refusal("private-words", typed=["Acme; Borealis"]))
        self.assertIn("Write a name first", self.refusal("private-words", words=[], typed=["  "]))
        self.assertFalse(personal_data.WORDS_FILE.exists())

    def test_a_ticked_name_stays_as_it_is_beside_a_typed_one(self) -> None:
        personal_data.change_words(["Acme, Inc"])
        self.change("private-words", words=["Acme, Inc", ".dotfiles"], typed=["* Borealis"])
        self.assertEqual(personal_data.private_words(), ["Acme, Inc", ".dotfiles", "Borealis"])

    def test_the_private_names_come_back_with_undo(self) -> None:
        answer = self.change("private-words", words=["Acme", "Borealis"])
        self.assertEqual(personal_data.private_words(), ["Acme", "Borealis"])
        self.change("restore", change=answer["change"])
        self.assertFalse(personal_data.WORDS_FILE.exists())

    def test_a_name_left_out_stays_without_a_tick_until_the_user_ticks_it(self) -> None:
        def ticks() -> dict[str, bool]:
            answer = json.loads(self.get("/api/setup/private-words")[1])
            return {**{word: True for word in answer["words"]}, **{name["word"]: name["is_ticked"] for name in answer["suggestions"]}}
        with mock.patch.multiple(privacy, private_github_names=dict, mailbox_names=dict, common_words=set,
                                 private_project_names=lambda: {"Zorbaco": "private project", "Flimzy": "private project"}):
            self.assertEqual(ticks(), {"Zorbaco": True, "Flimzy": True})
            answer = self.change("private-words", words=["Zorbaco"], declined=["Flimzy"])
            self.assertEqual(ticks(), {"Zorbaco": True, "Flimzy": False})
            self.change("private-words", words=["Zorbaco"], declined=["Flimzy"], typed=["Quuxly"])
            self.assertEqual(personal_data.private_words(), ["Zorbaco", "Quuxly"])
            self.change("private-words", words=["Quuxly", "Flimzy"], declined=["Zorbaco"])
            self.assertEqual(ticks(), {"Quuxly": True, "Flimzy": True, "Zorbaco": False})
            self.change("private-words", declined=["Quuxly", "Flimzy", "Zorbaco"])
            self.assertEqual(ticks(), {"Flimzy": False, "Zorbaco": False})
        self.assertIn("Another program", self.refusal("restore", change=answer["change"]))

    def test_the_undo_of_the_private_names_brings_a_tick_back(self) -> None:
        answer = self.change("private-words", declined=["Acme"])
        self.assertEqual(personal_data.declined_words(), ["Acme"])
        self.change("restore", change=answer["change"])
        self.assertEqual(personal_data.declined_words(), [])

    def test_a_name_added_while_the_form_was_open_stays(self) -> None:
        personal_data.change_words(["Acme"])
        self.change("private-words", words=["Borealis"])
        self.assertEqual(personal_data.private_words(), ["Acme", "Borealis"])

    def test_the_form_of_the_private_names_reads_the_list_and_the_proposals(self) -> None:
        personal_data.change_words(["Acme"])
        with mock.patch.object(privacy, "suggestions", return_value=[privacy.Suggestion("borealis", "private repository", False)]):
            self.assertEqual(json.loads(self.get("/api/setup/private-words")[1]), {"words": ["Acme"], "suggestions": [
                {"word": "borealis", "note": "private repository", "is_ticked": True}]})


class Linear(SetupCase):
    def connect(self, team: str = "SHOP") -> dict:
        self.change("linear/access", key=SECRET)
        return self.change("linear/connect", workspace="acme", team=team)

    def test_a_key_and_a_team_connect_the_project_and_sign_the_user_in(self) -> None:
        self.assertEqual(self.change("linear/access", key=f" {SECRET}\n"), {
            "workspace": "acme", "teams": [{"key": "SHOP", "name": "Shop"}, {"key": "OPS", "name": "Operations"}]})
        self.assertEqual(self.status_of("linear"), setup.MISSING)
        answer = self.change("linear/connect", workspace="acme", team="SHOP")
        self.assertEqual((self.status_of("linear"), self.status_of("linear_sign_in")), (setup.READY, setup.READY))
        self.assertEqual(self.config()["tracker"], {"kind": "linear", "team": "SHOP", "workspace": "acme"})
        self.assertEqual(sorted(answer["uncommitted"]["files"]), [".claude/settings.json", ".kulmine/config.json", ".mcp.json"])
        self.assertTrue((self.home / "linear_headers.py").is_file())

    def test_no_answer_and_no_project_file_holds_the_credential(self) -> None:
        self.change("linear/access", key=SECRET)
        texts = [json.dumps(self.change("linear/connect", workspace="acme", team="SHOP")), json.dumps(self.state()),
                 *(file.read_text(errors="replace") for file in self.root.rglob("*") if file.is_file() and ".git/" not in str(file))]
        self.assertFalse([text for text in texts if SECRET in text])
        self.assertEqual(oct(linear_headers.KEYS.stat().st_mode & 0o777), "0o600")

    def test_undo_brings_the_files_back_and_redo_the_connection(self) -> None:
        state_after_undo = self.change("restore", change=self.connect()["change"])
        self.assertEqual((self.status_of("linear"), self.config()), (setup.MISSING, {}))
        self.assertFalse(linear_headers.KEYS.exists() or (self.root / ".mcp.json").exists())
        self.change("restore", change=state_after_undo["change"])
        self.assertEqual((self.status_of("linear"), self.status_of("linear_sign_in")), (setup.READY, setup.READY))
        self.assertEqual(oct(linear_headers.KEYS.stat().st_mode & 0o777), "0o600")

    def test_a_workspace_of_another_project_needs_no_new_credential(self) -> None:
        linear_headers.write_keys({"acme": SECRET})
        self.assertEqual(self.state()["linear"]["workspaces"], ["acme"])
        with mock.patch.object(linear, "access_with", side_effect=lambda credential, authorization: self.access(credential)):
            self.assertEqual(self.change("linear/access", workspace="acme")["workspace"], "acme")
            self.assertIn("no Linear credential for gone", self.refusal("linear/access", workspace="gone"))

    def test_a_refused_credential_says_why_and_changes_nothing(self) -> None:
        self.assertIn("Linear refused the key", self.refusal("linear/access", key="wrong"))
        self.assertIn("Paste the key", self.refusal("linear/access", client_id="only one code"))
        self.assertIn("Paste the credential again", self.refusal("linear/connect", workspace="acme", team="SHOP"))
        self.change("linear/access", key=SECRET)
        self.assertIn("Pick one of the teams", self.refusal("linear/connect", workspace="acme", team="SALES"))
        self.assertEqual(self.status_of("linear"), setup.MISSING)
        self.assertFalse(linear_headers.KEYS.exists())

    def test_a_colleague_signs_in_to_the_workspace_of_the_project_alone(self) -> None:
        self.connect()
        linear_headers.KEYS.unlink()
        self.assertEqual(self.status_of("linear_sign_in"), setup.MISSING)
        self.assertIn('workspace "other"', self.refusal("linear/sign-in", key="lin_api_b"))
        self.assertFalse(linear_headers.KEYS.exists())
        project_files = [(self.root / file).read_text() for file in setup_api.PROJECT_FILES]
        self.assertEqual(self.change("linear/sign-in", key=SECRET)["uncommitted"]["files"], self.state()["uncommitted"]["files"])
        self.assertEqual(self.status_of("linear_sign_in"), setup.READY)
        self.assertEqual([(self.root / file).read_text() for file in setup_api.PROJECT_FILES], project_files)


class DesktopApp(SetupCase):
    def wait_for_install(self) -> dict:
        deadline = time.time() + 5
        while (state := self.state())["desktop_install"]["is_running"]:
            self.assertLess(time.time(), deadline)
            time.sleep(0.01)
        return state

    def test_the_install_runs_in_the_background_once(self) -> None:
        has_built = threading.Event()
        with mock.patch.object(desktop, "install", side_effect=lambda: has_built.wait(5)) as install:
            self.assertTrue(self.change("desktop")["desktop_install"]["is_running"])
            self.assertTrue(self.change("desktop")["desktop_install"]["is_running"])
            has_built.set()
            self.assertEqual(self.wait_for_install()["desktop_install"], {"is_running": False, "error": ""})
            install.assert_called_once()

    def test_a_failed_build_tells_its_reason(self) -> None:
        with mock.patch.object(desktop, "install", side_effect=desktop.NotBuilt("macOS needs its Command Line Tools")), \
                mock.patch.object(setup_api, "print", create=True):
            self.change("desktop")
            self.assertIn("Command Line Tools", self.wait_for_install()["desktop_install"]["error"])


if __name__ == "__main__":
    unittest.main()
