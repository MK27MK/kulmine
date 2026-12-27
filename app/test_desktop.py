"""The build of the desktop app and the way `kulmine open` reaches it, without compiling or opening it. Run with
`python3 -m unittest`."""

from __future__ import annotations

import json
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import desktop  # noqa: E402
import webapp  # noqa: E402


class Desktop(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.replace(desktop, "CLAUDE_FOLDER", self.base / "claude")
        self.replace(desktop, "APP", self.base / "Applications" / "kulmine.app")
        self.replace(desktop.sys, "platform", "darwin")

    def replace(self, module: object, name: str, replacement: object) -> None:
        patch = mock.patch.object(module, name, replacement)
        patch.start()
        self.addCleanup(patch.stop)

    def install_plugin(self, name: str, last_updated: str) -> Path:
        """A copy of kulmine installed from the marketplace."""
        copy = self.base / "cache" / name
        (copy / "bin").mkdir(parents=True)
        (copy / "bin" / "kulmine").touch()
        registry = desktop.CLAUDE_FOLDER / "plugins" / "installed_plugins.json"
        registry.parent.mkdir(parents=True, exist_ok=True)
        plugins = json.loads(registry.read_text())["plugins"] if registry.is_file() else {"kulmine@kulmine": []}
        plugins["kulmine@kulmine"].append({"installPath": str(copy), "lastUpdated": last_updated})
        registry.write_text(json.dumps({"plugins": plugins}))
        return copy

    def install_app(self, source_version: str) -> None:
        (desktop.APP / "Contents").mkdir(parents=True)
        (desktop.APP / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"KulmineSourceVersion": source_version}))

    def test_the_latest_installed_copy_comes_first(self) -> None:
        older = self.install_plugin("older", "2026-01-01")
        latest = self.install_plugin("latest", "2026-02-01")
        self.assertEqual(desktop.installed_copies(), [latest, older])

    def test_an_app_built_from_a_branch_runs_that_branch(self) -> None:
        self.assertEqual(desktop.information()["KulmineFolder"], str(desktop.PLUGIN))

    def test_an_app_built_from_the_loaded_copy_follows_its_updates(self) -> None:
        (desktop.CLAUDE_FOLDER / "skills").mkdir(parents=True)
        (desktop.CLAUDE_FOLDER / "skills" / "kulmine").symlink_to(desktop.PLUGIN)
        self.assertNotIn("KulmineFolder", desktop.information())

    def test_an_update_builds_the_app_only_when_its_source_changed(self) -> None:
        with mock.patch.object(desktop, "build") as build:
            desktop.update()
            self.install_app(desktop.source_version())
            desktop.update()
            build.assert_not_called()
            desktop.APP.joinpath("Contents", "Info.plist").write_bytes(plistlib.dumps({"KulmineSourceVersion": "older"}))
            desktop.update()
            build.assert_called_once()

    def test_a_failed_build_keeps_the_installed_app(self) -> None:
        self.install_app("older")
        with mock.patch.object(desktop.subprocess, "run", return_value=mock.Mock(returncode=0)), \
                mock.patch.object(desktop, "run", side_effect=desktop.NotBuilt("error: no such module")), \
                self.assertRaises(desktop.NotBuilt):
            desktop.build()
        self.assertEqual([file.name for file in desktop.APP.parent.iterdir()], ["kulmine.app"])

    def test_the_app_opens_on_an_address_of_its_own_scheme(self) -> None:
        self.install_app("")
        with mock.patch.object(desktop.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            self.assertTrue(desktop.show("http://127.0.0.1:41000/pages/plan/checkout.html"))
        self.assertEqual(run.call_args.args[0],
                         ["/usr/bin/open", "-a", str(desktop.APP), "kulmine://127.0.0.1:41000/pages/plan/checkout.html"])
        self.assertEqual(desktop.information()["CFBundleURLTypes"][0]["CFBundleURLSchemes"], ["kulmine"])

    def test_the_browser_opens_the_address_where_the_app_is_missing(self) -> None:
        with mock.patch.dict("os.environ"), mock.patch("webbrowser.open", return_value=True) as browser:
            desktop.os.environ.pop("BROWSER", None)
            self.assertTrue(webapp.show("http://127.0.0.1:41000/"))
        browser.assert_called_once_with("http://127.0.0.1:41000/")

    def test_a_chosen_browser_wins_over_the_app(self) -> None:
        self.install_app("")
        with mock.patch.dict("os.environ", {"BROWSER": "firefox"}), mock.patch.object(desktop, "show") as app, \
                mock.patch("webbrowser.open", return_value=True) as browser:
            webapp.show("http://127.0.0.1:41000/")
        app.assert_not_called()
        browser.assert_called_once()


if __name__ == "__main__":
    unittest.main()
