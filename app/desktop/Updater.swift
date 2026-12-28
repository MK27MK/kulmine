// Keeps the app equal to the copy of kulmine that Claude Code loads, with the conventions of Sparkle, the updater of most
// macOS apps: it builds the update in the background, proposes the restart when the user comes back to the app, and leaves a
// "Check for Updates…" in the menu. An app opened after an update builds it first, so its first screen is already the new one.
import AppKit

@MainActor
final class Updater {
    /// The version of the code this process runs. An update replaces the files of the app under it, so it is read once.
    private let runningVersion = Bundle.main.object(forInfoDictionaryKey: "KulmineSourceVersion") as? String ?? ""
    private let browser: Browser
    private static let secondsWithoutKeys: TimeInterval = 3
    /// The update on the disk that waits for a restart.
    private var ready: (version: String, app: URL)?
    private var postponedVersion: String?
    private var isChecking = false
    /// The last version whose build failed. The app builds it again only when the user asks.
    private var failedVersion: String? {
        get { UserDefaults.standard.string(forKey: "failed-version") }
        set { UserDefaults.standard.set(newValue, forKey: "failed-version") }
    }

    init(browser: Browser) { self.browser = browser }

    var isUpdateReady: Bool { ready != nil }

    /// Builds the update an app finds at its launch and starts the new app in its place, on the addresses this one was asked
    /// to open. Returns whether the new app took over.
    func updateAtLaunch(openingAddresses addresses: () -> [URL]) async -> Bool {
        isChecking = true
        defer { isChecking = false }
        guard let version = await newVersion(), version != failedVersion else { return false }
        browser.mainWindow.show(progress: "Updating kulmine…")
        do {
            guard let app = try await build() else { return false }
            try await start(app, with: Session(addresses: addresses()))
            return true
        } catch {
            failedVersion = version
            tellFailure(error)
            return false
        }
    }

    enum Occasion { case timer, returnToApp, menu }

    /// Looks for an update and builds it. The restart is proposed on the user's return to the app, before they start to work,
    /// and when they ask in the menu.
    func check(on occasion: Occasion) async {
        let isAskedByUser = occasion == .menu
        // The user's own request waits for the end of a check in progress.
        while isAskedByUser && isChecking { try? await Task.sleep(for: .milliseconds(100)) }
        guard !isChecking else { return }
        isChecking = true
        defer { isChecking = false }
        guard let version = await newVersion() else {
            ready = nil
            if isAskedByUser { browser.tell("kulmine is up to date.") }
            return
        }
        if ready?.version != version {
            guard isAskedByUser || version != failedVersion else { return }
            do {
                guard let app = try await build() else { return }
                ready = (version, app)
            } catch {
                failedVersion = version
                return tellFailure(error)
            }
        }
        if isAskedByUser || occasion == .returnToApp && version != postponedVersion { await proposeRestart(isAskedByUser: isAskedByUser) }
    }

    /// The version of kulmine's code when it differs from the running one.
    private func newVersion() async -> String? {
        guard let version = try? await Kulmine.run("app", "version"), version != runningVersion else { return nil }
        return version
    }

    /// Puts the update in place of this app on the disk. Nil when the user moved the app to the Trash meanwhile.
    private func build() async throws -> URL? {
        let folder = Bundle.main.bundleURL.deletingLastPathComponent().path
        let appPath = try await Kulmine.run("app", "update", "--folder", folder)
        return appPath.isEmpty ? nil : URL(fileURLWithPath: appPath)
    }

    private func proposeRestart(isAskedByUser: Bool) async {
        guard let ready else { return }
        // A dialog that opens while the user types takes their keys, and Return would restart the app.
        while CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .keyDown) < Self.secondsWithoutKeys && !isAskedByUser {
            try? await Task.sleep(for: .seconds(1))
        }
        let hasUnsavedText = await browser.hasUnsavedText()
        // An unasked question waits for a return that it leaves undisturbed.
        guard isAskedByUser || NSApp.isActive && !hasUnsavedText && !browser.isShowingDialog else { return }
        let alert = NSAlert()
        alert.messageText = "An update of kulmine is ready"
        alert.informativeText = hasUnsavedText ?"You have unsaved text, and a restart loses it."
            : "Restart the app to use it now, or get it the next time you open the app. Your projects and pages come back as you left them."
        alert.addButton(withTitle: "Restart Now")
        alert.addButton(withTitle: "Later")
        guard await browser.answer(to: alert) == .alertFirstButtonReturn else {
            postponedVersion = ready.version
            return
        }
        do { try await start(ready.app, with: await browser.session()) } catch { tellFailure(error) }
    }

    /// Starts the updated app, which opens `session`, and quits this one.
    private func start(_ app: URL, with session: Session) async throws {
        session.save()
        let configuration = NSWorkspace.OpenConfiguration()
        configuration.createsNewApplicationInstance = true
        configuration.environment = ProcessInfo.processInfo.environment
        do { try await NSWorkspace.shared.openApplication(at: app, configuration: configuration) } catch {
            _ = Session.taken()
            throw error
        }
        NSApp.terminate(nil)
    }

    private func tellFailure(_ error: Error) {
        browser.tell("kulmine failed to update", details: "This version keeps working. To try again, choose Check for Updates… in the "
            + "kulmine menu.\n\n\(error.localizedDescription)")
    }
}

/// What the user had open, for the app that starts after an update.
struct Session: Codable {
    /// A screen or a page of a project. `place` holds its scrolled positions, in the form `updates.js`, the script that loads
    /// a screen again after an update, gives them.
    struct Screen: Codable {
        let root: String
        let address: String
        let place: String?
    }

    /// The project in the main window, and the screens the user left open in the others.
    var shownScreen: Screen?
    var otherScreens: [Screen] = []
    var pages: [Screen] = []
    /// The position in `pages` of the tab in front, or nil for the project.
    var frontPage: Int?
    /// The addresses the user asked for while the app was updating.
    var addresses: [URL] = []

    private static let key = "session"

    func save() {
        UserDefaults.standard.set(try? JSONEncoder().encode(self), forKey: Self.key)
        UserDefaults.standard.synchronize()
    }

    /// The saved session, which opens once.
    static func taken() -> Session? {
        guard let saved = UserDefaults.standard.data(forKey: key) else { return nil }
        UserDefaults.standard.removeObject(forKey: key)
        return try? JSONDecoder().decode(Session.self, from: saved)
    }
}
