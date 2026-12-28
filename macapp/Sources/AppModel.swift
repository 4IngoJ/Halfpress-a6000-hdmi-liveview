import AppKit
import Observation

/// Owns the camera program, the preview server and the tablet.
@Observable
final class AppModel {
    private(set) var ready = false
    private(set) var problem: String?
    private(set) var camera = CameraState()
    let tablet: Tablet

    @ObservationIgnored let helper: Helper
    @ObservationIgnored let server: FrameServer

    var hasUnsavedPhoto: Bool { camera.message?.hasPrefix("PHOTO NOT SAVED") == true }
    var pageURL: URL { helper.url }

    /// What the pages show about the tablet, as a JavaScript object
    var pageState: String {
        let state = PageState(on: tablet.on, status: tablet.status, mirrorH: tablet.mirrorH,
                              mirrorV: tablet.mirrorV, turns: tablet.turns, lag: tablet.lag)
        guard let data = try? JSONEncoder().encode(state) else { return "{}" }
        return String(decoding: data, as: UTF8.self)
    }

    init() {
        let environment = ProcessInfo.processInfo.environment
        let port = environment["A6000_PORT"].flatMap(UInt16.init) ?? 6331
        let framePort = environment["A6000_FRAMES"].flatMap(UInt16.init) ?? 6332
        helper = Helper(port: port)
        server = FrameServer(port: framePort, pageOrigin: "http://127.0.0.1:\(port)")
        tablet = Tablet(server: server)
    }

    func start() {
        Task {
            do {
                try server.start()
                try await helper.start()
                ready = true
            } catch {
                problem = error.localizedDescription
                return
            }
            // For trying the tablet page in a browser without clicking through the app
            if ProcessInfo.processInfo.environment["A6000_TABLET"] != nil { tablet.toggle() }
            while !Task.isCancelled {
                camera = await helper.state()
                tablet.refreshLag()
                try? await Task.sleep(for: .seconds(1))
            }
        }
    }

    func stop() {
        tablet.stop()
        helper.stop()
    }

    func handle(_ message: String, openWindow: () -> Void) {
        switch message {
        case "tablet": tablet.toggle()
        case "mirrorH": tablet.mirrorH.toggle()
        case "mirrorV": tablet.mirrorV.toggle()
        case "rotate": tablet.turns = (tablet.turns + 1) % 4
        case "open":
            openWindow()
            NSApp.activate()
        case "quit": NSApp.terminate(nil)
        default: break
        }
    }
}
