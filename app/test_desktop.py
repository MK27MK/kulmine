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
        self.system_applications, self.user_applications = self.base / "Applications", self.base / "home" / "Applications"
        self.system_applications.mkdir()
        self.replace(desktop, "APPLICATIONS", (self.system_applications, self.user_applications))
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

    def install_app(self, source_version: str = "", folder: Path | None = None,
                    identifier: str = desktop.IDENTIFIER) -> Path:
        app = (folder or self.system_applications) / "kulmine.app"
        (app / "Contents").mkdir(parents=True, exist_ok=True)
        (app / "Contents" / "Info.plist").write_bytes(
            plistlib.dumps({"CFBundleIdentifier": identifier, "KulmineSourceVersion": source_version}))
        return app

    def replace_compiler(self, failure: Exception | None = None) -> None:
        """Builds the app without its program, or fails with `failure`."""
        self.replace(desktop.subprocess, "run", mock.Mock(return_value=mock.Mock(returncode=0)))
        self.replace(desktop, "run", mock.Mock(side_effect=failure))

    def link_loaded_copy(self) -> None:
        (desktop.CLAUDE_FOLDER / "skills").mkdir(parents=True)
        (desktop.CLAUDE_FOLDER / "skills" / "kulmine").symlink_to(desktop.PLUGIN)

    def test_the_latest_installed_copy_comes_first(self) -> None:
        older = self.install_plugin("older", "2026-01-01")
        latest = self.install_plugin("latest", "2026-02-01")
        self.assertEqual(desktop.installed_copies(), [latest, older])

    def test_an_app_built_from_a_branch_runs_that_branch(self) -> None:
        self.assertEqual(desktop.information()["KulmineFolder"], str(desktop.PLUGIN))

    def test_an_app_built_from_the_loaded_copy_follows_its_updates(self) -> None:
        self.link_loaded_copy()
        self.assertNotIn("KulmineFolder", desktop.information())

    def test_the_app_goes_among_the_apps_of_every_user(self) -> None:
        self.replace_compiler()
        self.assertEqual(desktop.install(), self.system_applications / "kulmine.app")
        self.assertEqual(desktop.installed_app(), self.system_applications / "kulmine.app")

    def test_a_user_without_write_access_gets_the_app_in_their_own_folder(self) -> None:
        self.replace_compiler()
        self.system_applications.chmod(0o555)
        self.addCleanup(self.system_applications.chmod, 0o755)
        self.assertEqual(desktop.install(), self.user_applications / "kulmine.app")

    def test_an_install_leaves_one_app(self) -> None:
        self.replace_compiler()
        older_app = self.install_app("older", self.user_applications)
        desktop.install()
        self.assertFalse(older_app.exists())

    def test_the_app_of_another_program_stays(self) -> None:
        self.replace_compiler()
        other_app = self.install_app(identifier="com.example.kulmine")
        with self.assertRaises(desktop.NotBuilt):
            desktop.install()
        self.assertTrue(other_app.exists())
        self.assertIsNone(desktop.installed_app())

    def test_an_update_builds_the_app_only_when_its_source_changed(self) -> None:
        with mock.patch.object(desktop, "build") as build:
            self.assertIsNone(desktop.update())
            app = self.install_app(desktop.source_version())
            self.assertEqual(desktop.update(), app)
            build.assert_not_called()
            self.install_app("older")
            self.assertEqual(desktop.update(), app)
            build.assert_called_once_with(self.system_applications)

    def test_an_update_keeps_the_app_in_its_folder(self) -> None:
        self.replace_compiler()
        self.install_app(desktop.source_version())
        app = self.install_app("older", self.base / "elsewhere")
        self.assertEqual(desktop.update(self.base / "elsewhere"), app)
        self.assertEqual(desktop.installed_information(app)["KulmineSourceVersion"], desktop.source_version())

    def test_an_app_built_from_a_merged_branch_moves_to_the_loaded_copy(self) -> None:
        self.replace_compiler()
        app = desktop.install()
        self.assertIn("KulmineFolder", desktop.installed_information(app))
        self.link_loaded_copy()
        desktop.update()
        self.assertNotIn("KulmineFolder", desktop.installed_information(app))

    def test_a_failed_build_keeps_the_installed_app(self) -> None:
        self.replace_compiler(desktop.NotBuilt("error: no such module"))
        app = self.install_app("older")
        with self.assertRaises(desktop.NotBuilt):
            desktop.install()
        self.assertEqual(desktop.installed_information(app)["KulmineSourceVersion"], "older")
        self.assertEqual([file.name for file in self.system_applications.iterdir()], ["kulmine.app"])

    def test_the_app_opens_on_an_address_of_its_own_scheme(self) -> None:
        app = self.install_app()
        with mock.patch.object(desktop.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            self.assertTrue(desktop.show("http://127.0.0.1:41000/pages/plan/checkout.html"))
        self.assertEqual(run.call_args.args[0],
                         ["/usr/bin/open", "-a", str(app),"kulmine://127.0.0.1:41000/pages/plan/checkout.html"])
        self.assertEqual(desktop.information()["CFBundleURLTypes"][0]["CFBundleURLSchemes"], ["kulmine"])

    def test_the_browser_opens_the_address_where_the_app_is_missing(self) -> None:
        with mock.patch.dict("os.environ"), mock.patch("webbrowser.open", return_value=True) as browser:
            desktop.os.environ.pop("BROWSER", None)
            self.assertTrue(webapp.show("http://127.0.0.1:41000/"))
        browser.assert_called_once_with("http://127.0.0.1:41000/")

    def test_a_chosen_browser_wins_over_the_app(self) -> None:
        self.install_app()
        with mock.patch.dict("os.environ", {"BROWSER": "firefox"}), mock.patch.object(desktop, "show") as app, \
                mock.patch("webbrowser.open", return_value=True) as browser:
            webapp.show("http://127.0.0.1:41000/")
        app.assert_not_called()
        browser.assert_called_once()


if __name__ == "__main__":
    unittest.main()
