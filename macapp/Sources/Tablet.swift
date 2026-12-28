import Foundation
import Observation

/// The Android tablet in the teleprompter. Mirroring and rotation are remembered.
@Observable
final class Tablet {
    private static let offStatus = "Android tablet by USB"
    private(set) var on = false
    private(set) var status = Tablet.offStatus
    private(set) var lag = 0
    var mirrorH = UserDefaults.standard.bool(forKey: "mirrorH") { didSet { save() } }
    var mirrorV = UserDefaults.standard.bool(forKey: "mirrorV") { didSet { save() } }
    var turns = UserDefaults.standard.integer(forKey: "turns") { didSet { save() } }

    /// The same display in a window on this Mac
    var window = false { didSet { send() } }

    @ObservationIgnored private let server: FrameServer
    @ObservationIgnored private var watching: Task<Void, Never>?

    init(server: FrameServer) {
        self.server = server
        send()
    }

    func toggle() {
        on.toggle()
        send()
        watching?.cancel()
        lag = 0
        server.lag.withLock { $0 = 0 }
        guard on else {
            status = Self.offStatus
            let port = server.port
            Task.detached { ADB.disconnect(port: port) }
            return
        }
        status = "Connecting ..."
        watching = Task {
            var opened = false
            while !Task.isCancelled {
                let result = await ADB.connect(port: server.port, open: !opened)
                if Task.isCancelled { return }
                status = result.status
                opened = result.connected
                try? await Task.sleep(for: .seconds(3))
            }
        }
    }

    func refreshLag() {
        let new = on ? server.lag.withLock { $0 } : 0
        if new != lag { lag = new }
    }

    /// Synchronous, because the app is about to end
    func stop() {
        watching?.cancel()
        if on { ADB.disconnect(port: server.port) }
    }

    private func save() {
        UserDefaults.standard.set(mirrorH, forKey: "mirrorH")
        UserDefaults.standard.set(mirrorV, forKey: "mirrorV")
        UserDefaults.standard.set(turns, forKey: "turns")
        send()
    }

    private func send() {
        server.show(Display(on: on || window, mirrorH: mirrorH, mirrorV: mirrorV, turns: turns))
    }
}
