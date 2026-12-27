# Native shell for the desktop app

Answers the technical question of KMN-108 (App: open all your projects in one desktop app).

## Decision

The desktop app is a small macOS program in Swift that shows kulmine's local web app in WebKit, the web engine of macOS. `kulmine app` builds it on the user's computer. The sidebar of projects belongs to the web app, so the browser shows it too, on every system.

## Options

| | Swift and WebKit | Electron | Tauri | Web app installed from the browser |
|---|---|---|---|---|
| Size of the app | Under 1 MB | Over 100 MB, with a browser inside | A few MB | None |
| Build tools on the user's computer | Command Line Tools for Xcode, already there wherever macOS runs its own `git` | Node and npm packages | Rust and npm packages | None |
| Systems | macOS | macOS, Windows, Linux | macOS, Windows, Linux | All |
| Several projects in one window | Yes | Yes | Yes | No: each project has its own address, and an installed web app covers one |

## Reasons

- kulmine runs on the Python standard library and plain JavaScript, with nothing to install. Electron and Tauri would each add a package manager and a chain of dependencies to a plugin that has none.
- macOS stops an app that was downloaded without [notarization by Apple](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution), which takes a paid developer account. An app built on the user's own computer needs none.
- The screens stay in one place, the web app. The Swift code covers only the work of a window: tabs, menus, the folder dialog, downloads and links to other apps.

## Consequences

- Windows and Linux keep the browser, with the same sidebar.
- The first build takes about a minute, and macOS may ask to install its Command Line Tools before it.
- A new screen needs no change to the desktop app. A change to the Swift code reaches the user when the app rebuilds itself after an update of kulmine.
