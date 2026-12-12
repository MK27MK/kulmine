"""`kulmine linear`: the project files it writes and the status line the hook shows. Run with
`python3 -I -m unittest discover -p 'test_*.py'` in this folder."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import linear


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
            linear.connect(root, "acme")
            self.assertEqual(json.loads((root / ".claude/settings.json").read_text())["enabledMcpjsonServers"],
                             ["github", "linear-acme"])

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

    def test_asks_to_connect_when_the_key_or_the_server_is_missing(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(linear, "stored_keys", return_value={}):
            root = project(d, {"kind": "linear", "team": "ENG", "workspace": "acme"},
                           mcp={"mcpServers": {"linear-acme": {}}})
            self.assertIn("run `kulmine linear`", linear.status(root))

    def test_silent_without_a_tracker(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(linear.status(project(d, None)))


if __name__ == "__main__":
    unittest.main()
