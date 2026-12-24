"""`kulmine linear`: the project files it writes and the status line the hook shows. Run with
`python3 -I -m unittest discover -p 'test_*.py'` in this folder."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import linear
import linear_headers


def project(folder: str, tracker: dict | None, mcp: dict | None = None, settings: dict | None = None) -> Path:
    root = Path(folder)
    (root / ".kulmine").mkdir()
    (root / ".kulmine/config.json").write_text(json.dumps({"language": "it", "tracker": tracker}))
    if mcp is not None:
        (root / ".mcp.json").write_text(json.dumps(mcp))
    if settings is not None:
        (root / ".claude").mkdir()
        (root / ".claude/settings.json").write_text(json.dumps(settings))
    return root


class ConnectTest(unittest.TestCase):
    def test_writes_server_approval_and_workspace_and_replaces_old_linear_servers(self):
        old = {"type": "http", "url": "https://mcp.linear.app/mcp"}
        with tempfile.TemporaryDirectory() as d:
            root = project(d, {"kind": "linear", "team": "ENG"},
                           mcp={"mcpServers": {"linear-old": old, "github": {"url": "https://example.com"}}},
                           settings={"hooks": {}, "enabledMcpjsonServers": ["linear-old", "github"]})
            with mock.patch.object(linear, "stored_keys", return_value={"acme": "lin_api_a"}):
                self.assertEqual(linear.connect(root, "acme"), ["linear-old"])
            servers = json.loads((root / ".mcp.json").read_text())["mcpServers"]
            self.assertEqual(set(servers), {"github", "linear-acme"})
            self.assertIn("'acme'", servers["linear-acme"]["headersHelper"])
            settings = json.loads((root / ".claude/settings.json").read_text())
            self.assertEqual(settings["enabledMcpjsonServers"], ["github", "linear-acme"])
            self.assertEqual(settings["hooks"], {})
            config = json.loads((root / ".kulmine/config.json").read_text())
            self.assertEqual(config["tracker"], {"kind": "linear", "team": "ENG", "workspace": "acme"})
            self.assertEqual(config["language"], "it")
            with mock.patch.object(linear, "stored_keys", return_value={"acme": "lin_api_a"}):
                linear.connect(root, "acme")
            self.assertEqual(json.loads((root / ".claude/settings.json").read_text())["enabledMcpjsonServers"],
                             ["github", "linear-acme"])

    def test_an_agent_workspace_gets_the_helper_that_renews_its_token(self):
        with tempfile.TemporaryDirectory() as d:
            root = project(d, {"kind": "linear", "team": "ENG"})
            with mock.patch.object(linear, "stored_keys", return_value={"acme": {"client_id": "c"}}):
                linear.connect(root, "acme")
            helper = json.loads((root / ".mcp.json").read_text())["mcpServers"]["linear-acme"]["headersHelper"]
            self.assertEqual(helper, linear.AGENT_HELPER.format(workspace="acme"))

    def test_helper_prints_the_header_of_its_own_workspace(self):
        with tempfile.TemporaryDirectory() as home:
            keys = Path(home) / ".config/kulmine/linear.json"
            keys.parent.mkdir(parents=True)
            keys.write_text(json.dumps({"acme": "lin_api_a", "other": "lin_api_b"}))
            command = linear.HELPER.format(workspace="acme")
            printed = subprocess.run(command, shell=True, capture_output=True, text=True, env={"HOME": home, "PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin"})
            self.assertEqual(json.loads(printed.stdout), {"Authorization": "Bearer lin_api_a"})
            missing = subprocess.run(linear.HELPER.format(workspace="none"), shell=True, capture_output=True, text=True,
                                     env={"HOME": home, "PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin"})
            self.assertNotEqual(missing.returncode, 0)
            self.assertEqual(missing.stdout, "")


class HeadersTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(linear_headers, "KEYS", Path(folder.name) / "linear.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_personal_key_and_a_fresh_app_token(self):
        later = int(time.time()) + 10 * 24 * 3600
        linear_headers.write_keys({"me": "lin_api_a", "bot": {"client_id": "c", "client_secret": "s",
                                                             "access_token": "lin_oauth_t", "expires_at": later}})
        self.assertEqual(linear_headers.authorization("me"), "Bearer lin_api_a")
        self.assertEqual(linear_headers.authorization("bot"), "Bearer lin_oauth_t")
        self.assertTrue(linear_headers.is_agent("bot"))
        self.assertFalse(linear_headers.is_agent("me"))
        with self.assertRaises(LookupError):
            linear_headers.authorization("none")

    def test_an_app_token_close_to_its_expiry_is_renewed_and_stored(self):
        linear_headers.write_keys({"bot": {"client_id": "c", "client_secret": "s", "access_token": "old",
                                           "expires_at": int(time.time()) + 60}})
        renewed = {"access_token": "new", "expires_at": int(time.time()) + 30 * 24 * 3600}
        with mock.patch.object(linear_headers, "request_token", return_value=renewed) as request:
            self.assertEqual(linear_headers.authorization("bot"), "Bearer new")
        request.assert_called_once_with("c", "s")
        self.assertEqual(linear_headers.read_keys()["bot"]["access_token"], "new")
        self.assertEqual(oct(linear_headers.KEYS.stat().st_mode & 0o777), "0o600")


class AuthorshipTest(unittest.TestCase):
    def test_an_issue_the_app_wrote_is_a_proposal_until_a_person_edits_its_description(self):
        by_app = {"creator": None, "botActor": {"type": "oauthClient"}, "history": {"nodes": []}}
        self.assertTrue(linear.written_by_agent(by_app))
        self.assertTrue(linear.written_by_agent({"creator": {"app": True}, "history": {"nodes": [
            {"updatedDescription": True, "descriptionUpdatedBy": [{"app": True}]}]}}))
        self.assertFalse(linear.written_by_agent({**by_app, "history": {"nodes": [
            {"updatedDescription": True, "descriptionUpdatedBy": [{"app": False}]}]}}))
        self.assertFalse(linear.written_by_agent({**by_app, "history": {"nodes": [
            {"updatedDescription": True, "descriptionUpdatedBy": None, "actor": {"app": False}}]}}))
        self.assertFalse(linear.written_by_agent({"creator": {"app": False}, "botActor": None}))

    def test_no_answer_when_the_agent_acts_as_the_person(self):
        with mock.patch.object(linear_headers, "is_agent", return_value=False):
            self.assertEqual(linear.proposals("acme", ["ENG-1"]), [])

    def test_names_only_the_issues_the_agent_wrote(self):
        answers = {"ENG-1": {"identifier": "ENG-1", "creator": {"app": True}},
                   "ENG-2": {"identifier": "ENG-2", "creator": {"app": False}}, "ENG-3": None}
        with mock.patch.object(linear_headers, "is_agent", return_value=True), \
                mock.patch.object(linear_headers, "authorization", return_value="Bearer t"), \
                mock.patch.object(linear, "authorship", side_effect=lambda issue_id, _: answers[issue_id]):
            self.assertEqual(linear.proposals("acme", list(answers)), ["ENG-1"])


class CheckTest(unittest.TestCase):
    def test_refuses_a_key_of_another_workspace_or_without_the_team(self):
        with self.assertRaises(ValueError):
            linear.check("acme", {"ENG"}, {"team": "ENG", "workspace": "other"})
        with self.assertRaises(ValueError):
            linear.check("acme", {"OPS"}, {"team": "ENG"})
        linear.check("acme", {"ENG"}, {"team": "ENG", "workspace": "acme"})


class StatusTest(unittest.TestCase):
    def test_names_the_tools_of_a_connected_project(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(linear, "stored_keys", return_value={"acme": "k"}):
            root = project(d, {"kind": "linear", "team": "ENG", "workspace": "acme"},
                           mcp={"mcpServers": {"linear-acme": {}}})
            self.assertIn("`mcp__linear-acme__*`", linear.status(root))
            self.assertIn("Load the `kulmine:issue-tracking` skill", linear.status(root))

    def test_asks_to_connect_when_the_key_or_the_server_is_missing(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(linear, "stored_keys", return_value={}):
            root = project(d, {"kind": "linear", "team": "ENG", "workspace": "acme"},
                           mcp={"mcpServers": {"linear-acme": {}}})
            self.assertIn("run `kulmine linear`", linear.status(root))
            self.assertIn("Load the `kulmine:issue-tracking` skill", linear.status(root))

    def test_silent_without_a_tracker(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(linear.status(project(d, None)))


if __name__ == "__main__":
    unittest.main()
