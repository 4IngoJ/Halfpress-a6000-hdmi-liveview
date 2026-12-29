import Foundation

/// Runs a6000_remote.py, which talks to the camera. It exits by itself when this app is gone.
final class Helper {
    let url: URL
    private let port: UInt16
    private var process: Process?
    private var input: Pipe?

    private static let log = URL.libraryDirectory.appending(path: "Logs/Halfpress.log")

    init(port: UInt16) {
        self.port = port
        url = URL(string: "http://127.0.0.1:\(port)/")!
    }

    func start() async throws {
        if await answers() { return }       // already running, for example from a terminal: use it and leave it alone
        let pythons = ["/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"]
        guard let python = pythons.first(where: FileManager.default.isExecutableFile),
              let resources = Bundle.main.resourceURL else {
            throw HelperError(text: "Python 3 is missing. Install it with: brew install python libusb")
        }
        FileManager.default.createFile(atPath: Self.log.path, contents: nil)

        let process = Process()
        let input = Pipe()
        process.executableURL = URL(filePath: python)
        process.arguments = [resources.appending(path: "a6000_remote.py").path, "--no-browser",
                             "--port", String(port), "--exit-with-stdin"]
        process.environment = ProcessInfo.processInfo.environment.merging([
            "PYTHONPATH": resources.appending(path: "lib").path, "PYTHONDONTWRITEBYTECODE": "1",
        ]) { _, new in new }
        process.standardInput = input
        process.standardOutput = FileHandle.nullDevice
        process.standardError = try? FileHandle(forWritingTo: Self.log)
        try process.run()
        self.process = process
        self.input = input

        // Python can take several seconds after an update or on a busy Mac. If it fails, it exits, and the loop ends at once.
        let end = ContinuousClock.now + .seconds(60)
        while ContinuousClock.now < end {
            if await answers() { return }
            guard process.isRunning else { break }
            try await Task.sleep(for: .milliseconds(100))
        }
        let reason = (try? String(contentsOf: Self.log, encoding: .utf8))?
            .split(separator: "\n").last.map(String.init)
        throw HelperError(text: reason ?? "The camera program did not start.")
    }

    func state() async -> CameraState {
        guard let (data, _) = try? await URLSession.shared.data(from: url.appending(path: "api/state")),
              let state = try? JSONDecoder().decode(CameraState.self, from: data) else { return CameraState() }
        return state
    }

    /// Runs an action of the camera program -> why it was not possible, or nil
    func post(_ action: String, _ body: some Encodable & Sendable) async -> String? {
        var request = URLRequest(url: url.appending(path: "api/\(action)"))
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try? JSONEncoder().encode(body)
        guard let (data, response) = try? await URLSession.shared.data(for: request) else { return "The camera program does not answer." }
        guard (response as? HTTPURLResponse)?.statusCode != 200 else { return nil }
        return (try? JSONDecoder().decode([String: String].self, from: data))?["error"] ?? "Not possible right now."
    }

    /// Closing its input makes the program release the camera and exit
    func stop() {
        guard let process, process.isRunning else { return }
        try? input?.fileHandleForWriting.close()
        let end = Date.now.addingTimeInterval(5)
        while process.isRunning && Date.now < end { usleep(50_000) }
        if process.isRunning { process.terminate() }
    }

    private func answers() async -> Bool {
        var request = URLRequest(url: url.appending(path: "api/state"))
        request.timeoutInterval = 1
        let response = try? await URLSession.shared.data(for: request).1 as? HTTPURLResponse
        return response?.statusCode == 200
    }
}
