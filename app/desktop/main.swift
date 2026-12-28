// kulmine's desktop app for macOS: the web app in a window of its own. `desktop.py` builds it.
import AppKit
import WebKit

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuItemValidation {
    private static let checkSeconds: TimeInterval = 5 * 60
    private static let checkTitle = "Check for Updates…"
    private lazy var browser = Browser()
    private lazy var updater = Updater(browser: browser)
    private var hasLaunched = false
    /// The addresses to open once the launch ends.
    private var waitingAddresses: [URL] = []

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.mainMenu = makeMenu()
        browser.mainWindow.window.makeKeyAndOrderFront(nil)
        Task { await launch() }
        Timer.scheduledTimer(withTimeInterval: Self.checkSeconds, repeats: true) { [weak self] _ in
            Task { await self?.check() }
        }
    }

    private func launch() async {
        browser.mainWindow.show(progress: "Opening your projects…")
        // A session comes from the version before, so this one is the update.
        if let session = Session.taken() {
            waitingAddresses = session.addresses + waitingAddresses
            if session.shownScreen != nil || !session.pages.isEmpty { await browser.open(session) }
        } else if await updater.updateAtLaunch(openingAddresses: { [self] in waitingAddresses }) {
            return
        }
        hasLaunched = true
        await open(waitingAddresses)
    }

    /// The addresses `kulmine open` sends, and the folders the user drops on the app's icon.
    func application(_ application: NSApplication, open urls: [URL]) {
        if hasLaunched { Task { await open(urls) } } else { waitingAddresses += urls }
    }

    private func open(_ urls: [URL]) async {
        for url in urls {
            if url.isFileURL { await browser.addProject(at: url.path) } else { await browser.open(Kulmine.webAddress(url)) }
        }
        if browser.mainWindow.webView == nil { await browser.openLastProject() }
    }

    private func check() async {
        guard hasLaunched else { return }
        await browser.keepServersRunning()
        await updater.check(on: .timer)
    }

    func applicationDidBecomeActive(_ notification: Notification) {
        guard hasLaunched else { return }
        Task {
            await browser.refreshShownServer()
            await updater.check(on: .returnToApp)
        }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool {
        if !hasVisibleWindows { browser.mainWindow.window.makeKeyAndOrderFront(nil) }
        return true
    }

    func applicationSupportsSecureRestorableState(_ app: NSApplication) -> Bool { true }

    // MARK: Menu

    /// Gives the menu item of the updates the title of the action it performs now.
    func validateMenuItem(_ menuItem: NSMenuItem) -> Bool {
        if menuItem.action == #selector(checkForUpdates) { menuItem.title = updater.isUpdateReady ? "Restart to Update…" : Self.checkTitle }
        return true
    }

    @objc private func checkForUpdates() { Task { await updater.check(on: .menu) } }
    @objc private func addProject() { Task { await browser.addProject() } }
    @objc private func goBack() { browser.frontView?.goBack() }
    @objc private func goForward() { browser.frontView?.goForward() }
    @objc private func reload() { browser.frontView?.reload() }
    @objc private func zoomIn() { zoom(by: 1.1) }
    @objc private func zoomOut() { zoom(by: 1 / 1.1) }
    @objc private func resetZoom() { browser.frontView?.pageZoom = 1 }
    @objc private func openInBrowser() {
        if let url = browser.frontView?.url { NSWorkspace.shared.open(url) }
    }

    private func zoom(by factor: CGFloat) {
        if let view = browser.frontView { view.pageZoom = min(3, max(0.5, view.pageZoom * factor)) }
    }

    private func makeMenu() -> NSMenu {
        let menu = NSMenu()
        let windowMenu = submenu("Window", [
            item("Minimize", #selector(NSWindow.performMiniaturize), "m"),
            item("Zoom", #selector(NSWindow.performZoom)),
        ])
        NSApp.windowsMenu = windowMenu.submenu
        menu.items = [
            submenu("kulmine", [
                item("About kulmine", #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
                item(Self.checkTitle, #selector(checkForUpdates)),
                .separator(),
                item("Hide kulmine", #selector(NSApplication.hide), "h"),
                item("Hide Others", #selector(NSApplication.hideOtherApplications), "h", [.command, .option]),
                item("Show All", #selector(NSApplication.unhideAllApplications)),
                .separator(),
                item("Quit kulmine", #selector(NSApplication.terminate), "q"),
            ]),
            submenu("File", [
                item("Add Project…", #selector(addProject), "o"),
                item("Open in Browser", #selector(openInBrowser), "o", [.command, .shift]),
                .separator(),
                item("Close", #selector(NSWindow.performClose), "w"),
            ]),
            submenu("Edit", [
                item("Undo", Selector(("undo:")), "z"),
                item("Redo", Selector(("redo:")), "z", [.command, .shift]),
                .separator(),
                item("Cut", #selector(NSText.cut), "x"),
                item("Copy", #selector(NSText.copy(_:)), "c"),
                item("Paste", #selector(NSText.paste), "v"),
                item("Select All", #selector(NSText.selectAll), "a"),
            ]),
            submenu("View", [
                item("Back", #selector(goBack), "["),
                item("Forward", #selector(goForward), "]"),
                item("Reload", #selector(reload), "r"),
                .separator(),
                item("Actual Size", #selector(resetZoom), "0"),
                item("Zoom In", #selector(zoomIn), "+"),
                item("Zoom Out", #selector(zoomOut), "-"),
                .separator(),
                item("Enter Full Screen", #selector(NSWindow.toggleFullScreen), "f", [.command, .control]),
            ]),
            windowMenu,
        ]
        return menu
    }

    private func submenu(_ title: String, _ items: [NSMenuItem]) -> NSMenuItem {
        let parent = NSMenuItem()
        parent.submenu = NSMenu(title: title)
        parent.submenu?.items = items
        return parent
    }

    private func item(_ title: String, _ action: Selector, _ key: String = "",
                      _ modifiers: NSEvent.ModifierFlags = .command) -> NSMenuItem {
        let menuItem = NSMenuItem(title: title, action: action, keyEquivalent: key)
        menuItem.keyEquivalentModifierMask = modifiers
        return menuItem
    }
}

MainActor.assumeIsolated {
    let application = NSApplication.shared, delegate = AppDelegate()
    application.delegate = delegate
    application.setActivationPolicy(.regular)
    // The application holds its delegate weakly.
    withExtendedLifetime(delegate) { application.run() }
}
