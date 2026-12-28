import Foundation

/// Forwards the tablet's 127.0.0.1 port to this Mac over USB and opens the picture page there.
nonisolated enum ADB {
    private static let path = ["/opt/homebrew/bin/adb", "/usr/local/bin/adb",
                               NSHomeDirectory() + "/Library/Android/sdk/platform-tools/adb"]
        .first(where: FileManager.default.isExecutableFile)

    @concurrent
    static func connect(port: UInt16, open: Bool) async -> (connected: Bool, status: String) {
        guard path != nil else { return (false, "adb is missing. Install it with: brew install android-platform-tools") }
        let state = run("get-state")
        guard state.ok else {
            if state.output.contains("unauthorized") { return (false, "Tap Allow on the tablet to permit USB debugging.") }
            if state.output.contains("more than one") { return (false, "Connect only one Android device by USB.") }
            return (false, "No tablet found. Connect it by USB and turn on USB debugging.")
        }
        let forwarded = run("reverse", "--list").output.contains("tcp:\(port)")
        if !forwarded || open {
            let reverse = run("reverse", "tcp:\(port)", "tcp:\(port)")
            guard reverse.ok else { return (false, "USB forwarding failed: \(reverse.output)") }
            let start = run("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", "http://127.0.0.1:\(port)/tablet")
            guard start.ok else { return (false, "The browser on the tablet did not open.") }
        }
        return (true, "Showing on the tablet.")
    }

    static func disconnect(port: UInt16) {
        _ = run("reverse", "--remove", "tcp:\(port)")
    }

    /// Runs `adb -d`, that is for the device connected by USB
    private static func run(_ arguments: String...) -> (ok: Bool, output: String) {
        guard let path else { return (false, "") }
        let process = Process()
        let pipe = Pipe()
        process.executableURL = URL(filePath: path)
        process.arguments = ["-d"] + arguments
        process.standardOutput = pipe
        process.standardError = pipe
        guard (try? process.run()) != nil else { return (false, "") }
        // A hanging adb must not hang the app
        let timeout = DispatchWorkItem { process.terminate() }
        DispatchQueue.global().asyncAfter(deadline: .now() + 8, execute: timeout)
        let data = (try? pipe.fileHandleForReading.readToEnd()) ?? Data()
        process.waitUntilExit()
        timeout.cancel()
        return (process.terminationStatus == 0, String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines))
    }
}
