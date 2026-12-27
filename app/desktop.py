#!/usr/bin/env python3
"""kulmine's desktop app for macOS: a window of its own around the web app, with the user's projects in the sidebar.

    desktop.py [--no-open]   build the app, put it in ~/Applications and open it
    desktop.py update        build the installed app again when its source changed, as after an update of kulmine

The source is the Swift code in `desktop/`. The app is built on the user's computer with the Command Line Tools for Xcode,
the package that also gives macOS its `git`: an app built there needs no notarization by Apple. The app runs `update` at
each launch, and the new build serves from the next launch. Standard library only, Python 3.9 or later.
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
APP = Path.home() / "Applications" / "kulmine.app"
IDENTIFIER = "io.github.mk27mk.kulmine"
URL_SCHEME = "kulmine"
OLDEST_MACOS = "14.0"
CLAUDE_FOLDER = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


class NotBuilt(Exception):
    """The reason the build failed."""


def source_version() -> str:
    """A hash that changes with the source of the app."""
    digest = hashlib.sha256()
    for file in (Path(__file__), SOURCE / "icon.icns", *sorted(SOURCE.glob("*.swift"))):
        digest.update(file.name.encode() + file.read_bytes())
    return digest.hexdigest()[:16]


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
    """The content of the app's `Info.plist`."""
    entries = {
        "CFBundleIdentifier": IDENTIFIER, "CFBundleName": "kulmine", "CFBundleDisplayName": "kulmine",
        "CFBundleExecutable": "kulmine", "CFBundleIconFile": "icon", "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0", "CFBundleVersion": "1", "LSMinimumSystemVersion": OLDEST_MACOS,
        "LSApplicationCategoryType": "public.app-category.developer-tools", "NSHighResolutionCapable": True,
        # This computer serves the web app over http.
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        # A project's folder dropped on the app's icon joins the sidebar.
        "CFBundleDocumentTypes": [{"CFBundleTypeName": "Folder", "CFBundleTypeRole": "Viewer",
                                   "LSHandlerRank": "None", "LSItemContentTypes": ["public.folder"]}],
        # macOS hands an app only the addresses it declares, and declaring http would make this one a web browser.
        "CFBundleURLTypes": [{"CFBundleURLName": IDENTIFIER, "CFBundleURLSchemes": [URL_SCHEME]}],
        "KulmineSourceVersion": source_version(),
    }
    # An app built from a checkout Claude Code does not load, like the worktree of a branch, runs that checkout.
    if PLUGIN not in installed_copies():
        entries["KulmineFolder"] = str(PLUGIN)
    return entries


def run(command: list[str]) -> None:
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode:
        raise NotBuilt((completed.stderr or completed.stdout).strip() or f"{command[0]} failed")


def build() -> None:
    """Build the app and put it in place of the installed one. An app that is running goes on with its old build."""
    if sys.platform != "darwin":
        raise NotBuilt("the desktop app runs on macOS only. Here, `kulmine open` shows the same projects in the browser")
    if subprocess.run(["/usr/bin/xcrun", "--find", "swiftc"], capture_output=True).returncode:
        raise NotBuilt("macOS needs its Command Line Tools to build the app. Install them with `xcode-select --install`, "
                       "then run `kulmine app` again")
    APP.parent.mkdir(parents=True, exist_ok=True)
    # On the same disk as the app, so that the last step is a rename.
    with tempfile.TemporaryDirectory(dir=APP.parent, prefix=".kulmine-") as folder:
        built_app, replaced_app = Path(folder) / "kulmine.app", Path(folder) / "replaced.app"
        contents = built_app / "Contents"
        (contents / "MacOS").mkdir(parents=True)
        (contents / "Resources").mkdir()
        # The drawing of `assets/logo.svg` on Apple's grid for icons: a rounded square of 824 pixels in a canvas of 1024.
        shutil.copy(SOURCE / "icon.icns", contents / "Resources" / "icon.icns")
        (contents / "Info.plist").write_bytes(plistlib.dumps(information()))
        # Most of the first build goes on macOS's own modules: kept in the user's temporary folder, they serve the next one.
        modules = Path(tempfile.gettempdir()) / "kulmine-swift-modules"
        run(["/usr/bin/xcrun", "swiftc", "-O", "-swift-version", "5", "-module-cache-path", str(modules),
             "-target", f"{os.uname().machine}-apple-macosx{OLDEST_MACOS}", "-o", str(contents / "MacOS" / "kulmine"),
             *map(str, sorted(SOURCE.glob("*.swift")))])
        run(["/usr/bin/codesign", "--force", "--sign", "-", str(built_app)])
        if APP.exists():
            APP.rename(replaced_app)
        built_app.rename(APP)


def update() -> None:
    """Build the installed app again when its source changed."""
    try:
        installed = plistlib.loads((APP / "Contents" / "Info.plist").read_bytes())
    except (OSError, ValueError):
        return
    if installed.get("KulmineSourceVersion") != source_version():
        build()


def show(url: str = "") -> bool:
    """Open the installed app, on the web app's address `url` when given. False when the app is missing or fails to open."""
    if sys.platform != "darwin" or not APP.is_dir():
        return False
    address = [f"{URL_SCHEME}://{url.split('://', 1)[1]}"] if url else []
    return subprocess.run(["/usr/bin/open", "-a", str(APP), *address], capture_output=True).returncode == 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine app", description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("action", nargs="?", choices=["install", "update"], default="install",
                        help="install builds the app and opens it (default); update builds the installed app again when "
                             "its source changed")
    parser.add_argument("--open", action=argparse.BooleanOptionalAction, default=True, help="open the app after an install")
    options = parser.parse_args(argv)
    try:
        if options.action == "update":
            update()
            return 0
        print("Building the app: the first time it takes about a minute.", flush=True)
        build()
    except (NotBuilt, OSError) as error:
        print(f"kulmine: {error}", file=sys.stderr)
        return 1
    print(f"kulmine is in {APP}")
    if options.open and not show():
        print(f"The app failed to open. Open it yourself from {APP.parent}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
