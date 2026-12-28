#!/usr/bin/env python3
"""kulmine's desktop app for macOS: a window of its own around the web app, with the user's projects in the sidebar.

    desktop.py [--folder DIR] [--no-open]   build the app, put it in /Applications and open it
    desktop.py update [--folder DIR]        build the installed app again when its source changed, and print its path
    desktop.py version                      print the version of the app's source

The source is the Swift code in `desktop/`. The user's computer builds the app with the Command Line Tools for Xcode, the
package that also gives macOS its `git`: an app built there needs no notarization, Apple's check of the apps people download.
The app keeps itself up to date with `version` and `update` (`Updater.swift`). Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
SOURCE = PLUGIN / "app" / "desktop"
APP_NAME = "kulmine.app"
# The folder of the apps of every user, then the one of a user without write access to it.
APPLICATIONS = (Path("/Applications"), Path.home() / "Applications")
IDENTIFIER = "io.github.mk27mk.kulmine"
URL_SCHEME = "kulmine"
OLDEST_MACOS = "14.0"
COMPILER_FLAGS = ("-O", "-swift-version", "5")
# macOS remembers the user's permission to read a folder, like Documents, for the app that meets this requirement. By default
# a local signature names one build, and macOS would ask again after every update.
SIGNATURE = ("--sign", "-", "--requirements", f'=designated => identifier "{IDENTIFIER}"')
# Most of the first build goes on macOS's own modules: kept here, they serve the next builds.
MODULES = Path(os.environ.get("KULMINE_CACHE") or Path.home() / ".cache" / "kulmine") / "swift-modules"
CLAUDE_FOLDER = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


class NotBuilt(Exception):
    """The reason the build failed."""


def installed_copies() -> list[Path]:
    """The copies of kulmine that Claude Code loads: the ones of the marketplace, the latest first, then the checkout linked
    in the skills folder. The app looks for kulmine in the same places and in the same order (`Kulmine.swift`)."""
    try:
        registry = json.loads((CLAUDE_FOLDER / "plugins" / "installed_plugins.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        registry = {}
    installs = [install for name, installs in (registry.get("plugins") or {}).items() if name.startswith("kulmine@")
                for install in installs]
    installs.sort(key=lambda install: str(install.get("lastUpdated") or ""), reverse=True)
    folders = [Path(install.get("installPath") or "") for install in installs] + [CLAUDE_FOLDER / "skills" / "kulmine"]
    return [folder.resolve() for folder in folders if (folder / "bin" / "kulmine").is_file()]


def information() -> dict:
    """The content of the app's `Info.plist`, without its version."""
    entries = {
        "CFBundleIdentifier": IDENTIFIER, "CFBundleName": "kulmine", "CFBundleDisplayName": "kulmine",
        "CFBundleExecutable": "kulmine", "CFBundleIconFile": "icon", "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0", "CFBundleVersion": "1", "LSMinimumSystemVersion": OLDEST_MACOS,
        "LSApplicationCategoryType": "public.app-category.developer-tools", "NSHighResolutionCapable": True,
        # This computer serves the web app over http.
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        # macOS shows this reason when it asks the user for access to a folder with their projects.
        **{f"NS{folder}FolderUsageDescription": "kulmine reads and writes the projects you keep in this folder."
           for folder in ("Documents", "Desktop", "Downloads")},
        # A project's folder dropped on the app's icon joins the sidebar.
        "CFBundleDocumentTypes": [{"CFBundleTypeName": "Folder", "CFBundleTypeRole": "Viewer",
                                   "LSHandlerRank": "None", "LSItemContentTypes": ["public.folder"]}],
        # macOS hands an app only the addresses it declares, and declaring http would make this one a web browser.
        "CFBundleURLTypes": [{"CFBundleURLName": IDENTIFIER, "CFBundleURLSchemes": [URL_SCHEME]}],
    }
    # An app built from a checkout that Claude Code ignores, like the worktree of a branch, runs that checkout. Once the
    # checkout is gone, the app runs the copy Claude Code loads, whose version differs by this entry: it updates to that copy.
    if PLUGIN not in installed_copies():
        entries["KulmineFolder"] = str(PLUGIN)
    return entries


def source_version() -> str:
    """A hash that changes with everything an app is built from."""
    digest = hashlib.sha256(plistlib.dumps(information()) + " ".join((*COMPILER_FLAGS, *SIGNATURE)).encode())
    for file in (SOURCE / "icon.icns", *sorted(SOURCE.glob("*.swift"))):
        digest.update(file.name.encode() + file.read_bytes())
    return digest.hexdigest()[:16]


def installed_information(app: Path) -> dict:
    """The `Info.plist` of an installed app of kulmine. Empty when the app is missing or belongs to someone else."""
    try:
        entries = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    except (OSError, ValueError):
        return {}
    return entries if entries.get("CFBundleIdentifier") == IDENTIFIER else {}


def installed_app() -> Path | None:
    """The app `kulmine open` opens, or None."""
    return next((folder / APP_NAME for folder in APPLICATIONS if installed_information(folder / APP_NAME)), None)


def run(command: list[str]) -> None:
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode:
        report = (completed.stderr or completed.stdout).strip()
        # The compiler prints the code around each error too, with the error again beside it.
        errors = [line for line in report.splitlines() if ": error: " in line]
        raise NotBuilt("\n".join(errors[:3]) or report or f"{command[0]} failed")


def build(folder: Path) -> Path:
    """Build the app in `folder`, in place of the one that is there, and return its path. An app that is running goes on with
    its old build, and a build that fails leaves the old one in its place."""
    if sys.platform != "darwin":
        raise NotBuilt("the desktop app runs on macOS only. Here, `kulmine open` shows the same projects in the browser")
    if subprocess.run(["/usr/bin/xcrun", "--find", "swiftc"], capture_output=True).returncode:
        raise NotBuilt("macOS needs its Command Line Tools to build the app. Install them with `xcode-select --install`, "
                       "then run `kulmine app` again")
    app = folder / APP_NAME
    if app.exists() and not installed_information(app):
        raise NotBuilt(f"{app} belongs to another program. Move it, then run `kulmine app` again")
    folder.mkdir(parents=True, exist_ok=True)
    # On the same disk as the app, so that the last step is a rename.
    with tempfile.TemporaryDirectory(dir=folder, prefix=".kulmine-") as workshop:
        built_app, replaced_app = Path(workshop) / APP_NAME, Path(workshop) / "replaced.app"
        contents = built_app / "Contents"
        (contents / "MacOS").mkdir(parents=True)
        (contents / "Resources").mkdir()
        # The drawing of `assets/logo.svg` on Apple's grid for icons: a rounded square of 824 pixels in a canvas of 1024.
        shutil.copy(SOURCE / "icon.icns", contents / "Resources" / "icon.icns")
        # Read before the compiler starts: a source that changes meanwhile then counts as a new version.
        (contents / "Info.plist").write_bytes(plistlib.dumps({**information(), "KulmineSourceVersion": source_version()}))
        run(["/usr/bin/xcrun", "swiftc", *COMPILER_FLAGS, "-module-cache-path", str(MODULES),
             "-target", f"{os.uname().machine}-apple-macosx{OLDEST_MACOS}", "-o", str(contents / "MacOS" / "kulmine"),
             *map(str, sorted(SOURCE.glob("*.swift")))])
        run(["/usr/bin/codesign", "--force", *SIGNATURE, str(built_app)])
        if app.exists():
            app.rename(replaced_app)
        try:
            built_app.rename(app)
        except OSError:
            if replaced_app.exists():
                replaced_app.rename(app)
            raise
    return app


def install() -> Path:
    """Build the app among the user's other apps. A copy in the other folder goes, or Spotlight would find two."""
    app = build(next((folder for folder in APPLICATIONS if os.access(folder, os.W_OK)), APPLICATIONS[-1]))
    for folder in APPLICATIONS:
        if folder / APP_NAME != app and installed_information(folder / APP_NAME):
            shutil.rmtree(folder / APP_NAME)
    return app


def update(folder: Path | None = None) -> Path | None:
    """Build the app in `folder` again when its source changed, or the installed app when that folder has none. Returns the
    path of the app, or None when the user removed it."""
    app = folder / APP_NAME if folder and installed_information(folder / APP_NAME) else installed_app()
    if app and installed_information(app).get("KulmineSourceVersion") != source_version():
        build(app.parent)
    return app


def show(url: str = "", app: Path | None = None) -> bool:
    """Open `app`, by default the installed one, on the web app's address `url` when given. False when the app is missing or
    fails to open."""
    app = app or installed_app()
    if sys.platform != "darwin" or not app:
        return False
    addresses = [f"{URL_SCHEME}://{url.split('://', 1)[1]}"] if url else []
    return subprocess.run(["/usr/bin/open", "-a", str(app), *addresses], capture_output=True).returncode == 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine app", description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("action", nargs="?", choices=["install", "update", "version"], default="install",
                        help="install builds the app and opens it (default); update builds the installed app again when "
                             "its source changed, and prints its path; version prints the version of the source")
    parser.add_argument("--folder", type=Path, metavar="DIR",
                        help="the folder of the app (default: /Applications, or ~/Applications for a user without write "
                             "access to it)")
    parser.add_argument("--open", action=argparse.BooleanOptionalAction, default=True, help="open the app after an install")
    options = parser.parse_args(argv)
    if options.action == "version":
        print(source_version())
        return 0
    try:
        if options.action == "update":
            print(update(options.folder) or "")
            return 0
        print("Building the app: the first time it takes about a minute.", flush=True)
        app = build(options.folder.resolve()) if options.folder else install()
    except (NotBuilt, OSError) as error:
        print(f"kulmine: {error}", file=sys.stderr)
        return 1
    print(f"kulmine is in {app}")
    if options.open and not show(app=app):
        print(f"The app failed to open. Open it yourself from {app.parent}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
