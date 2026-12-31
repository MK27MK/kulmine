"""`kulmine linear`: the project files it writes and the status line the hook shows. Run with
`python3 -I -m unittest discover -p 'test_*.py'` in this folder."""

from __future__ import annotations

import io
import json
import subprocess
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
            self.assertEqual(servers["linear-acme"]["headersHelper"], linear.HELPER.format(workspace="acme"))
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

    def test_the_rest_of_a_file_keeps_its_layout(self):
        with tempfile.TemporaryDirectory() as d:
            root = project(d, {"kind": "linear", "team": "ENG"})
            (root / ".mcp.json").write_text('{\n    "mcpServers": {\n        "github": {"url": "https://example.com"}\n    }\n}')
            linear.connect(root, "acme")
            text = (root / ".mcp.json").read_text()
            self.assertIn('\n        "github": {"url": "https://example.com"},\n        "linear-acme": {\n            "type"', text)

    def test_the_identity_the_command_asks_for(self):
        application, key = {"client_id": "c"}, "lin_api_a"
        cases = (([], {}, "application"), (["--me"], {}, "key"), ([], {"acme": key}, None),
                 (["--agent"], {"acme": key}, "application"), (["--me"], {"acme": application}, "key"),
                 (["--agent"], {"acme": application}, None))
        for options, stored, asked in cases:
            with self.subTest(options=options, stored=stored), tempfile.TemporaryDirectory() as d, \
                    mock.patch.object(linear_headers, "KEYS", Path(d) / "linear.json"), \
                    mock.patch.object(linear, "ask_app", return_value="acme") as ask_app, \
                    mock.patch.object(linear, "ask_personal_key", return_value="acme") as ask_personal_key, \
                    mock.patch("builtins.print"):
                linear_headers.write_keys(stored)
                root = project(d, {"kind": "linear", "team": "ENG", "workspace": "acme"})
                self.assertEqual(linear.main(["--root", str(root), *options]), 0)
                self.assertEqual((ask_app.called, ask_personal_key.called), (asked == "application", asked == "key"))
                self.assertTrue((Path(d) / "linear_headers.py").is_file())

    def test_helper_prints_the_header_of_its_own_workspace(self):
        with tempfile.TemporaryDirectory() as home:
            keys = Path(home) / ".config/kulmine/linear.json"
            keys.parent.mkdir(parents=True)
            keys.write_text(json.dumps({"acme": "lin_api_a", "other": "lin_api_b"}))
            with mock.patch.object(linear_headers, "KEYS", keys):
                linear.install_helper()
            command = linear.HELPER.format(workspace="acme")
            printed = subprocess.run(command, shell=True, capture_output=True, text=True, env={"HOME": home, "PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin"})
            self.assertEqual(json.loads(printed.stdout), {"Authorization": "Bearer lin_api_a"})
            missing = subprocess.run(linear.HELPER.format(workspace="none"), shell=True, capture_output=True, text=True,
                                     env={"HOME": home, "PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin"})
            self.assertNotEqual(missing.returncode, 0)
            self.assertEqual(missing.stdout, "")


class ProjectRootTest(unittest.TestCase):
    def test_a_folder_or_a_worktree_without_the_file_finds_the_project(self):
        with tempfile.TemporaryDirectory() as parent_folder:
            shop, worktree = (Path(parent_folder).resolve() / folder_name for folder_name in ("shop", "shop-cart"))
            (shop / "src").mkdir(parents=True)
            for arguments in (["init", "-q"], ["-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q",
                                               "--allow-empty", "-m", "Start"], ["worktree", "add", "-q", str(worktree)]):
                subprocess.run(["git", "-C", str(shop), *arguments], check=True, capture_output=True)
            project(str(shop), {"kind": "linear", "team": "ENG"})
            for start in (shop, shop / "src", worktree):
                self.assertEqual(linear.project_root(start), shop)
            project(str(worktree), {"kind": "linear", "team": "ENG"})
            self.assertEqual(linear.project_root(worktree), worktree)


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


class AccessTest(unittest.TestCase):
    ANSWER = {"data": {"organization": {"urlKey": "acme"}, "teams": {"nodes": [{"key": "ENG", "name": "Engineering"}]}}}

    def linear_api(self, answer: dict | Exception):
        """Linear's API with one answer to every request."""
        if isinstance(answer, Exception):
            return mock.patch.object(linear.urllib.request, "urlopen", side_effect=answer)
        response = mock.MagicMock()
        response.__enter__.return_value = io.BytesIO(json.dumps(answer).encode())
        return mock.patch.object(linear.urllib.request, "urlopen", return_value=response)

    def test_a_key_and_an_app_show_the_workspace_and_its_teams(self):
        with self.linear_api(self.ANSWER) as urlopen:
            self.assertEqual(linear.access_with_key("lin_api_a"), linear.Access("lin_api_a", "acme", {"ENG": "Engineering"}))
            self.assertEqual(urlopen.call_args[0][0].get_header("Authorization"), "lin_api_a")
        token = {"access_token": "t", "expires_at": 9}
        with self.linear_api(self.ANSWER) as urlopen, mock.patch.object(linear_headers, "request_token", return_value=token):
            access = linear.access_with_app("id", "secret")
            self.assertEqual(access.credential, {"client_id": "id", "client_secret": "secret", **token})
            self.assertEqual(urlopen.call_args[0][0].get_header("Authorization"), "Bearer t")

    def test_a_refusal_and_a_missing_connection_have_a_reason_each(self):
        refusal = linear.urllib.error.HTTPError(linear.API_URL, 401, "Unauthorized", None, None)
        for answer, reason in ((refusal, "copied the whole key"), (OSError("no route"), "check the connection"),
                               ({"errors": [{"message": "expired"}]}, "expired")):
            with self.subTest(reason), self.linear_api(answer), self.assertRaisesRegex(ValueError, reason):
                linear.access_with_key("lin_api_a")

    def test_the_refusal_of_an_app_names_its_two_codes(self):
        refusal = linear.urllib.error.HTTPError(linear_headers.TOKEN_URL, 401, "Unauthorized", None, io.BytesIO(b"invalid_client"))
        with self.linear_api(refusal), self.assertRaisesRegex(ValueError, "copied both codes whole"):
            linear.access_with_app("id", "secret")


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
            self.assertIn("Load the `kulmine:config` skill", linear.status(root))

    def test_leaves_out_the_rules_on_issues_the_project_disabled(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(linear, "stored_keys", return_value={"acme": "k"}):
            root = project(d, {"kind": "linear", "team": "ENG", "workspace": "acme"},
                           mcp={"mcpServers": {"linear-acme": {}}})
            linear.switches.turn(root, "skills/config/issues.md", is_on=False)
            self.assertIn("`mcp__linear-acme__*`", linear.status(root))
            self.assertNotIn("issues.md", linear.status(root))

    def test_asks_to_connect_when_the_key_or_the_server_is_missing(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(linear, "stored_keys", return_value={}):
            root = project(d, {"kind": "linear", "team": "ENG", "workspace": "acme"},
                           mcp={"mcpServers": {"linear-acme": {}}})
            self.assertIn("`kulmine open 'architecture#setup/linear_sign_in' --open`", linear.status(root))
            (root / ".kulmine/config.json").write_text(json.dumps({"tracker": {"kind": "linear", "team": "ENG"}}))
            self.assertIn("`kulmine open 'architecture#setup/linear' --open`", linear.status(root))
            self.assertIn("Load the `kulmine:config` skill", linear.status(root))

    def test_a_cloud_session_gets_the_workspace_and_no_command_to_run(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"CLAUDE_CODE_REMOTE": "true"}), \
                mock.patch.object(linear, "stored_keys", return_value={}):
            status = linear.status(project(d, {"kind": "linear", "team": "ENG", "workspace": "acme"})) or ""
            self.assertIn("`mcp__linear-acme__*`", status)
            self.assertIn("Load the `kulmine:config` skill", status)
            self.assertNotIn("`kulmine open", status)
            self.assertIn("`kulmine:config`", status)

    def test_silent_without_a_tracker(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(linear.status(project(d, None)))


if __name__ == "__main__":
    unittest.main()
