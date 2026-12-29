// The windows of the desktop app. The main window shows the screens of one project at a time and keeps the others as the user
// left them. A kulmine page opens in a tab beside it, as in a browser.
import AppKit
import WebKit

/// A window on the web app, or on a message with one button when there is nothing to show.
@MainActor
final class WebWindow: NSObject, NSWindowDelegate {
    let window: NSWindow
    var onClose: () -> Void = {}
    private(set) var webView: WKWebView?
    private var titleObservation: NSKeyValueObservation?
    private var onMessageButton: () -> Void = {}

    override init() {
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1360, height: 860),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        super.init()
        window.title = "kulmine"
        window.minSize = NSSize(width: 480, height: 400)
        window.isReleasedWhenClosed = false
        window.tabbingMode = .preferred
        // The bar of the window takes the background of the screens under it, `--bg` in `workspace.css`.
        window.titlebarAppearsTransparent = true
        window.backgroundColor = NSColor(name: nil) { appearance in
            NSColor(white: appearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? 0.043 : 0.969, alpha: 1)
        }
        window.delegate = self
        window.center()
    }

    func show(_ shownView: WKWebView) {
        guard webView !== shownView else { return }
        webView = shownView
        fill(with: shownView)
        titleObservation = shownView.observe(\.title, options: .initial) { [weak self] view, _ in
            MainActor.assumeIsolated {
                if let title = view.title, !title.isEmpty { self?.window.title = title }
            }
        }
        window.makeFirstResponder(shownView)
    }

    func show(message: String, button title: String, action: @escaping () -> Void) {
        onMessageButton = action
        let button = NSButton(title: title, target: self, action: #selector(pressMessageButton))
        button.keyEquivalent = "\r"
        button.controlSize = .large
        show(message, above: button)
    }

    func show(progress message: String) {
        let spinner = NSProgressIndicator()
        spinner.style = .spinning
        spinner.startAnimation(nil)
        show(message, above: spinner)
    }

    private func show(_ message: String, above control: NSView) {
        webView = nil
        titleObservation = nil
        window.title = "kulmine"
        let label = NSTextField(wrappingLabelWithString: message)
        label.alignment = .center
        label.isSelectable = true
        let messageStack = NSStackView(views: [label, control])
        messageStack.orientation = .vertical
        messageStack.spacing = 16
        messageStack.translatesAutoresizingMaskIntoConstraints = false
        let background = NSView()
        background.addSubview(messageStack)
        NSLayoutConstraint.activate([
            messageStack.centerXAnchor.constraint(equalTo: background.centerXAnchor),
            messageStack.centerYAnchor.constraint(equalTo: background.centerYAnchor),
            messageStack.widthAnchor.constraint(lessThanOrEqualToConstant: 440),
            messageStack.leadingAnchor.constraint(greaterThanOrEqualTo: background.leadingAnchor, constant: 24),
        ])
        fill(with: background)
    }

    private func fill(with view: NSView) {
        let frame = window.frame
        window.contentView = view
        window.setFrame(frame, display: true)
    }

    @objc private func pressMessageButton() { onMessageButton() }

    func windowWillClose(_ notification: Notification) { onClose() }
}

/// The web views of the app and the rules on where each address opens.
@MainActor
final class Browser: NSObject {
    let mainWindow = WebWindow()
    private var pageTabs: [WebWindow] = []
    /// The screens of each open project, by the port of its server.
    private var projectViews: [Int: WKWebView] = [:]
    private var rootByPort: [Int: String] = [:]
    /// The project that takes the main window as soon as its first screen arrives.
    private weak var loadingView: WKWebView?
    /// The screens of the last session in the projects still to open, by the folder of the project.
    private var savedScreenByRoot: [String: Session.Screen] = [:]
    /// The scrolled positions that a view takes back once its screen has loaded.
    private var placeByView: [WKWebView: String] = [:]
    private let configuration = WKWebViewConfiguration()
    private static let lastProjectKey = "last-project"

    override init() {
        super.init()
        configuration.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "kulmine")
        configuration.preferences.isElementFullscreenEnabled = true
        mainWindow.window.setFrameAutosaveName("main")
    }

    /// The window in use, also while its dialog has the keyboard or another app is active.
    private var frontWindow: WebWindow {
        let selectedTab = mainWindow.window.tabGroup?.selectedWindow
        return pageTabs.first { $0.window.isKeyWindow || $0.window.attachedSheet?.isKeyWindow == true }
            ?? pageTabs.first { $0.window === selectedTab } ?? mainWindow
    }

    var frontView: WKWebView? { frontWindow.webView }

    // MARK: Projects

    /// Opens the project the user left last, or the first of the sidebar.
    func openLastProject() async {
        await attempt { [self] in
            let projects = try await Kulmine.projects()
            let last = UserDefaults.standard.string(forKey: Self.lastProjectKey)
            if let root = projects.first(where: { $0 == last }) ?? projects.first {
                show(try await Kulmine.address(ofProject: root), root: root)
            } else {
                mainWindow.show(message: "Add the first project that uses kulmine: choose its folder.", button: "Add Project…") { [self] in
                    Task { await addProject() }
                }
            }
        }
    }

    func addProject() async {
        guard let path = await chooseFolder() else { return }
        await addProject(at: path)
    }

    func addProject(at path: String) async {
        do {
            let root = try await Kulmine.run("projects", "add", path)
            show(try await Kulmine.address(ofProject: root), root: root)
        } catch {
            tell(error.localizedDescription)
        }
    }

    private func chooseFolder() async -> String? {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.message = "Choose the folder of a project that uses kulmine."
        panel.prompt = "Add Project"
        // The next project often sits beside the last one.
        if let last = UserDefaults.standard.string(forKey: Self.lastProjectKey) {
            panel.directoryURL = URL(fileURLWithPath: last).deletingLastPathComponent()
        }
        mainWindow.window.makeKeyAndOrderFront(nil)
        return await panel.beginSheetModal(for: mainWindow.window) == .OK ? panel.url?.path : nil
    }

    /// Runs `work`, and shows its failure in the main window with a button that tries again.
    private func attempt(_ work: @escaping () async throws -> Void) async {
        do { try await work() } catch {
            mainWindow.show(message: error.localizedDescription, button: "Try Again") { [self] in
                Task { await attempt(work) }
            }
        }
    }

    // MARK: The session an update restarts

    private var allViews: [WKWebView] { Array(projectViews.values) + pageTabs.compactMap(\.webView) }

    func session() async -> Session {
        var session = Session()
        for (port, view) in projectViews {
            guard let screen = await savedScreen(of: view, port: port) else { continue }
            if view === mainWindow.webView { session.shownScreen = screen } else { session.otherScreens.append(screen) }
        }
        session.otherScreens += savedScreenByRoot.values
        for tab in pageTabs {
            guard let view = tab.webView, let port = view.url?.port, let page = await savedScreen(of: view, port: port) else { continue }
            if tab === frontWindow { session.frontPage = session.pages.count }
            session.pages.append(page)
        }
        return session
    }

    private func savedScreen(of view: WKWebView, port: Int) async -> Session.Screen? {
        guard let root = rootByPort[port], let address = view.url else { return nil }
        let place = await answer(of: view, to: "return updates.placeOnScreen()") as? String
        return Session.Screen(root: root, address: address.absoluteString, place: place)
    }

    /// Opens the session again: the project that was shown, and every page in its tab. The other projects open on the screen the
    /// user left once the user goes to them.
    func open(_ session: Session) async {
        savedScreenByRoot = Dictionary(session.otherScreens.map { ($0.root, $0) }) { first, _ in first }
        if let screen = session.shownScreen {
            savedScreenByRoot[screen.root] = screen
            await attempt { [self] in show(try await Kulmine.address(ofProject: screen.root), root: screen.root) }
        } else {
            await openLastProject()
        }
        var openedTabs: [Int: WebWindow] = [:]
        for (position, page) in session.pages.enumerated() {
            guard let server = try? await Kulmine.address(ofProject: page.root), let port = server.port else { continue }
            rootByPort[port] = page.root
            load(page, from: server, in: openTab(with: configuration))
            openedTabs[position] = pageTabs.last
        }
        let frontTab = session.frontPage.flatMap { openedTabs[$0] }
        (frontTab ?? mainWindow).window.makeKeyAndOrderFront(nil)
    }

    /// Loads a saved screen from the project's server, also when the server has a new port.
    private func load(_ screen: Session.Screen, from server: URL, in view: WKWebView) {
        guard var address = URLComponents(string: screen.address) else { return }
        address.port = server.port
        placeByView[view] = screen.place
        view.load(URLRequest(url: address.url ?? server))
    }

    func hasUnsavedText() async -> Bool {
        for view in allViews where await answer(of: view, to: "return updates.hasUnsavedText()") as? Bool == true { return true }
        return false
    }

    /// Runs a script on the module `updates.js` of a screen. Nil when the screen has none, as while it loads.
    private func answer(of view: WKWebView, to script: String, with arguments: [String: Any] = [:]) async -> Any? {
        try? await view.callAsyncJavaScript("const updates = await import('/updates.js'); " + script, arguments: arguments,
                                            contentWorld: .page)
    }

    // MARK: Addresses

    /// Opens an address of a kulmine server: a page in a tab, a screen in the main window. Another program's address is
    /// refused, since any app may send one here.
    func open(_ url: URL) async {
        guard let server = await Kulmine.server(at: url), let port = url.port else { return }
        rootByPort[port] = server.root
        if url.path.hasPrefix("/pages/") {
            if mainWindow.webView == nil { await openLastProject() }
            openTab(with: configuration).load(URLRequest(url: url))
        } else {
            show(url, root: server.root)
        }
        NSApp.activate()
    }

    /// Shows a project in the main window. The Pages screen of a project already open shows the screen the user left there.
    private func show(_ url: URL, root: String) {
        guard let port = url.port else { return }
        rootByPort[port] = root
        UserDefaults.standard.set(root, forKey: Self.lastProjectKey)
        let isOpen = projectViews[port] != nil
        let projectView = projectViews[port] ?? makeView(with: configuration)
        projectViews[port] = projectView
        let isHome = url.path == "/" && url.fragment == nil
        let isReturn = isOpen && isHome && mainWindow.webView !== projectView
        let savedScreen = savedScreenByRoot.removeValue(forKey: root)
        // The project on screen stays until the next one has something to show, so the window never goes blank between them.
        loadingView = isReturn || mainWindow.webView == nil ? nil : projectView
        if loadingView == nil { mainWindow.show(projectView) }
        if let savedScreen, isHome { load(savedScreen, from: url, in: projectView) } else if !isReturn { projectView.load(URLRequest(url: url)) }
        mainWindow.window.makeKeyAndOrderFront(nil)
    }

    private func makeView(with configuration: WKWebViewConfiguration) -> WKWebView {
        // A screen loaded before its window shows it needs the final width, or it lays itself out as on a phone.
        let view = WKWebView(frame: mainWindow.window.contentLayoutRect, configuration: configuration)
        view.navigationDelegate = self
        view.uiDelegate = self
        view.allowsBackForwardNavigationGestures = true
        view.allowsMagnification = true
        view.isInspectable = true
        view.underPageBackgroundColor = mainWindow.window.backgroundColor
        // A new view is white until its first screen: in the dark that would flash.
        view.alphaValue = 0
        return view
    }

    private func openTab(with configuration: WKWebViewConfiguration) -> WKWebView {
        let tab = WebWindow(), pageView = makeView(with: configuration)
        tab.show(pageView)
        tab.onClose = { [weak self, unowned tab] in self?.pageTabs.removeAll { $0 === tab } }
        pageTabs.append(tab)
        if mainWindow.window.isVisible {
            mainWindow.window.addTabbedWindow(tab.window, ordered: .above)
        }
        tab.window.makeKeyAndOrderFront(nil)
        return pageView
    }

    // MARK: Servers

    /// Pings the servers of the open projects, since an unused server stops, and restarts the servers that stopped anyway, as
    /// after a night of sleep.
    func keepServersRunning() async {
        for port in Set(allViews.compactMap { $0.url?.port }) {
            guard let root = rootByPort[port], let url = URL(string: "http://127.0.0.1:\(port)/"),
                  await Kulmine.server(at: url)?.root != root else { continue }
            await restartServer(of: root, from: port)
        }
    }

    /// Starts the project's server again when it stopped or when an update changed kulmine's code. The server usually takes
    /// its old port; when that is busy, the views follow it to the new one.
    func refreshShownServer() async {
        guard let port = mainWindow.webView?.url?.port, let root = rootByPort[port] else { return }
        await restartServer(of: root, from: port)
    }

    private func restartServer(of root: String, from oldPort: Int) async {
        guard let address = try? await Kulmine.address(ofProject: root), let port = address.port else { return }
        rootByPort[port] = root
        guard port != oldPort else { return }
        for view in allViews where view.url?.port == oldPort {
            guard let url = view.url, var movedAddress = URLComponents(url: url, resolvingAgainstBaseURL: false) else { continue }
            movedAddress.port = port
            if let movedURL = movedAddress.url { view.load(URLRequest(url: movedURL)) }
        }
        projectViews[port] = projectViews.removeValue(forKey: oldPort)
    }

    // MARK: Dialogs

    var isShowingDialog: Bool { ([mainWindow] + pageTabs).contains { $0.window.attachedSheet != nil } }

    func tell(_ message: String, details: String = "") {
        let alert = NSAlert()
        alert.messageText = message
        alert.informativeText = details
        alert.beginSheetModal(for: frontWindow.window)
    }

    func answer(to alert: NSAlert) async -> NSApplication.ModalResponse {
        await alert.beginSheetModal(for: frontWindow.window)
    }
}

// MARK: - The requests of a screen

extension Browser: WKScriptMessageHandlerWithReply {
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) async -> (Any?, String?) {
        // Only kulmine's own screens may ask, never a site embedded in a page.
        guard message.frameInfo.isMainFrame, ["127.0.0.1", "localhost"].contains(message.frameInfo.securityOrigin.host)
        else { return (nil, "unknown request") }
        switch message.body as? String {
        case "choose-folder":
            return (await chooseFolder() ?? NSNull(), nil)
        case "restart-server":
            if let port = message.webView?.url?.port, let root = rootByPort[port] { await restartServer(of: root, from: port) }
            return (NSNull(), nil)
        default:
            return (nil, "unknown request")
        }
    }
}

// MARK: - Link targets

extension Browser: WKNavigationDelegate {
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        guard let url = action.request.url else { return .cancel }
        if action.shouldPerformDownload { return .download }
        guard ["http", "https"].contains(url.scheme) else {
            // `about:blank`, `blob:` and the like belong to the page; `obsidian:` and `mailto:` belong to another app.
            if WKWebView.handlesURLScheme(url.scheme ?? "") || url.scheme == "javascript" { return .allow }
            if action.navigationType == .linkActivated { NSWorkspace.shared.open(url) }
            return .cancel
        }
        // A frame inside a page may show any site. A request without a frame asks for a new window, below.
        guard action.targetFrame?.isMainFrame == true else { return .allow }
        if Kulmine.isLocal(url), url.port == webView.url?.port || webView.url == nil { return .allow }
        if let server = await Kulmine.server(at: url) {
            // The sidebar goes to another project: this one stays as it is.
            if webView === mainWindow.webView { show(url, root: server.root); return .cancel }
            return .allow
        }
        NSWorkspace.shared.open(url)
        return .cancel
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse) async -> WKNavigationResponsePolicy {
        response.canShowMIMEType ? .allow : .download
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        webView.alphaValue = 1
        guard webView === loadingView else { return }
        loadingView = nil
        mainWindow.show(webView)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard let place = placeByView.removeValue(forKey: webView) else { return }
        Task { _ = await answer(of: webView, to: "updates.returnTo(place)", with: ["place": place]) }
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        // WebKit reports a cancelled navigation as a failure too, also when `decidePolicyFor` cancelled it.
        let frameLoadInterrupted = 102
        guard ![NSURLErrorCancelled, frameLoadInterrupted].contains((error as NSError).code),
              webView === mainWindow.webView || webView === loadingView else { return }
        Task { await attempt { [self] in
            guard let port = projectViews.first(where: { $0.value === webView })?.key, let root = rootByPort[port] else { return }
            projectViews[port] = nil
            show(try await Kulmine.address(ofProject: root), root: root)
        } }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { webView.reload() }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }
}

extension Browser: WKUIDelegate {
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction,
                 windowFeatures: WKWindowFeatures) -> WKWebView? {
        guard let url = action.request.url else { return nil }
        if Kulmine.isLocal(url), let port = url.port, rootByPort[port] != nil { return openTab(with: configuration) }
        NSWorkspace.shared.open(url)
        return nil
    }

    func webViewDidClose(_ webView: WKWebView) {
        pageTabs.first { $0.webView === webView }?.window.close()
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo) async {
        let alert = NSAlert()
        alert.messageText = message
        await alert.beginSheetModal(for: webView.window ?? mainWindow.window)
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo) async -> Bool {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        return await alert.beginSheetModal(for: webView.window ?? mainWindow.window) == .alertFirstButtonReturn
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo) async -> [URL]? {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        return await panel.beginSheetModal(for: webView.window ?? mainWindow.window) == .OK ? panel.urls : nil
    }
}

// MARK: - Files a page gives to download

extension Browser: WKDownloadDelegate {
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String) async -> URL? {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedFilename
        // The dialog already asked before replacing a file, and WebKit refuses a name that is taken.
        guard await panel.beginSheetModal(for: frontWindow.window) == .OK, let destination = panel.url else { return nil }
        try? FileManager.default.removeItem(at: destination)
        return destination
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if (error as NSError).code != NSURLErrorCancelled { tell(error.localizedDescription) }
    }
}
