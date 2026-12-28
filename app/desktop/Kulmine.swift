// The desktop app's side of kulmine's commands: the folder of kulmine and the environment its commands
// run in.
import Foundation

struct CommandFailure: LocalizedError {
    let reason: String
    var errorDescription: String? { reason }
}

/// A server of the web app, as its `/api/ping` describes it.
struct Server: Decodable {
    let root: String
}

enum Kulmine {
    /// The folder of kulmine: the checkout this app was built from when Claude Code does not load it, else the copy Claude
    /// Code loads. `installed_copies` in `desktop.py` looks in the same places and in the same order.
    static func folder() throws -> URL {
        let claudeFolder = environment["CLAUDE_CONFIG_DIR"].map { URL(fileURLWithPath: $0) }
            ?? FileManager.default.homeDirectoryForCurrentUser.appending(path: ".claude")
        var folders: [URL] = []
        if let builtFrom = Bundle.main.object(forInfoDictionaryKey: "KulmineFolder") as? String {
            folders.append(URL(fileURLWithPath: builtFrom))
        }
        if let registryData = try? Data(contentsOf: claudeFolder.appending(path: "plugins/installed_plugins.json")),
           let registry = try? JSONSerialization.jsonObject(with: registryData) as? [String: Any],
           let plugins = registry["plugins"] as? [String: [[String: Any]]] {
            let installs = plugins.filter { $0.key.hasPrefix("kulmine@") }.flatMap(\.value)
            let latestFirst = installs.sorted { ($0["lastUpdated"] as? String ?? "") > ($1["lastUpdated"] as? String ?? "") }
            folders += latestFirst.compactMap { $0["installPath"] as? String }.map { URL(fileURLWithPath: $0) }
        }
        folders.append(claudeFolder.appending(path: "skills/kulmine"))
        guard let found = folders.first(where: { FileManager.default.fileExists(atPath: $0.appending(path: "bin/kulmine").path) })
        else { throw CommandFailure(reason: "kulmine is not installed in Claude Code. Install the plugin, then try again.") }
        return found
    }

    /// The environment of the user's terminal. An app opened from the Finder gets none of it, and without it kulmine would
    /// miss the user's `python3`, `git` credentials and kulmine's own switches.
    static let environment: [String: String] = {
        let own = ProcessInfo.processInfo.environment
        let mark = "kulmine-environment"
        let shell = Process(), output = Pipe()
        shell.executableURL = URL(fileURLWithPath: own["SHELL"] ?? "/bin/zsh")
        shell.arguments = ["-ilc", "printf \(mark); /usr/bin/env -0; printf \(mark)"]
        shell.standardInput = FileHandle.nullDevice
        shell.standardOutput = output
        shell.standardError = FileHandle.nullDevice
        guard (try? shell.run()) != nil else { return own }
        // A shell may wait while macOS asks the user for access to a folder in its PATH, and a shell whose startup files read
        // the keyboard waits forever. An interactive shell ignores a request to terminate, and its commands hold its output
        // open: the deadline kills the whole group of processes.
        let deadline = DispatchWorkItem {
            kill(-shell.processIdentifier, SIGKILL)
            kill(shell.processIdentifier, SIGKILL)
        }
        DispatchQueue.global().asyncAfter(deadline: .now() + 30,execute: deadline)
        let printed = String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        deadline.cancel()
        let printedSections = printed.components(separatedBy: mark)
        guard printedSections.count >= 3 else { return own }
        var terminal: [String: String] = [:]
        for entry in printedSections[1].split(separator: "\0") {
            let pair = entry.split(separator: "=", maxSplits: 1, omittingEmptySubsequences: false)
            if pair.count == 2 { terminal[String(pair[0])] = String(pair[1]) }
        }
        return terminal.merging(own.filter { $0.key.hasPrefix("KULMINE_") }) { _, ownValue in ownValue }
    }()

    /// Runs a command of kulmine and returns the text it prints.
    @discardableResult
    static func run(_ arguments: String...) async throws -> String {
        try await withCheckedThrowingContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                continuation.resume(with: Result { try runAndWait(arguments) })
            }
        }
    }

    private static func runAndWait(_ arguments: [String]) throws -> String {
        let command = Process(), output = Pipe(), problems = Pipe()
        command.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        command.arguments = ["python3", try folder().appending(path: "bin/kulmine").path] + arguments
        command.environment = environment
        command.standardInput = FileHandle.nullDevice
        command.standardOutput = output
        command.standardError = problems
        try command.run()
        let printed = String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        let reason = String(decoding: problems.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        command.waitUntilExit()
        guard command.terminationStatus == 0 else {
            let failure = (reason.isEmpty ? printed : reason).trimmingCharacters(in: .whitespacesAndNewlines)
            // A terminal needs the name of the program that failed; the app's own window does not.
            throw CommandFailure(reason: failure.hasPrefix("kulmine: ") ? String(failure.dropFirst("kulmine: ".count)) : failure)
        }
        return printed.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// The address of the project's server, which starts when it is not running. Two starts at once would compete for the
    /// server's port, so a second request waits for the first.
    @MainActor
    static func address(ofProject root: String) async throws -> URL {
        if let serverStart = serverStartByRoot[root] { return try await serverStart.value }
        let serverStart = Task {
            let printed = try await run("open", "--no-open", "--root", root)
            // A failure to start is printed too: kulmine keeps the exit code at 0 for the agent.
            guard let range = printed.range(of: "http://127.0.0.1:", options: .backwards),
                  let url = URL(string: String(printed[range.lowerBound...])) else { throw CommandFailure(reason: printed) }
            return url
        }
        serverStartByRoot[root] = serverStart
        defer { serverStartByRoot[root] = nil }
        return try await serverStart.value
    }

    @MainActor private static var serverStartByRoot: [String: Task<URL, Error>] = [:]

    /// The projects of the sidebar, by name.
    static func projects() async throws -> [String] {
        try await run("projects", "list").split(separator: "\n").map(String.init)
    }

    /// The kulmine server at an address, or nil when another program answers there, or none.
    static func server(at url: URL) async -> Server? {
        guard isLocal(url), let ping = URL(string: "/api/ping", relativeTo: url),
              let (body, _) = try? await URLSession.shared.data(for: URLRequest(url: ping, timeoutInterval: 2)) else { return nil }
        return try? JSONDecoder().decode(Server.self, from: body)
    }

    /// The web address in a `kulmine:` address, which `show` in `desktop.py` sends: only the scheme differs.
    static func webAddress(_ url: URL) -> URL {
        guard url.scheme == "kulmine", var parts = URLComponents(url: url, resolvingAgainstBaseURL: false) else { return url }
        parts.scheme = "http"
        return parts.url ?? url
    }

    static func isLocal(_ url: URL) -> Bool {
        url.scheme == "http" && ["127.0.0.1", "localhost"].contains(url.host() ?? "")
    }
}
