import AppKit
import AVFoundation
import Observation
import ServiceManagement
import SwiftUI

/// Owns the camera program, the preview server, recording and the teleprompter.
@Observable
final class AppModel {
    private(set) var ready = false
    private(set) var problem: String?
    private(set) var camera = CameraState()
    let tablet: Tablet
    let updater = Updater()

    private var prompter = AppModel.savedPrompter()
    private var recordTo = UserDefaults.standard.string(forKey: "recordTo") ?? "mac"
    private var microphone = UserDefaults.standard.string(forKey: "microphone")     // "" is no sound, nil the system's choice
    private var recording: Date?
    private var notice = ""
    private var picture = Picture()
    private var cards: [Device] = []
    private var microphones: [Device] = []
    private var login = SMAppService.mainApp.status == .enabled
    private var selfViewOpen = false
    private var shortcuts: [String: String]     // also work while another app is in front
    private var updates: Bool?      // looks for new versions by itself, nil if this app cannot

    @ObservationIgnored let helper: Helper
    @ObservationIgnored let server: FrameServer
    @ObservationIgnored private let hotkeys = Hotkeys()
    @ObservationIgnored private let battery = BatteryWarning()
    @ObservationIgnored private var awake: (any NSObjectProtocol)?
    @ObservationIgnored private lazy var selfView = PageWindow(name: "Self-view", floating: true) { [unowned self] in
        AnyView(RemoteView(model: self, view: "float"))
    } onChange: { [unowned self] in selfViewOpen = $0 }
    @ObservationIgnored private lazy var prompterWindow = PageWindow(name: "Prompter", floating: false) { [unowned self] in
        AnyView(PageView(url: displayURL, framePort: server.port, state: "{}") { _, _ in })
    } onChange: { [unowned self] in tablet.window = $0 }

    private var recorder: Recorder { server.capture.recorder }
    private var displayURL: URL { URL(string: "http://127.0.0.1:\(server.port)/tablet")! }

    var hasUnsavedPhoto: Bool { camera.message?.hasPrefix("PHOTO NOT SAVED") == true }
    var isChangingCamera: Bool { camera.setup?.busy == true }
    var isRecording: Bool { recording != nil || camera.recording == true }
    var pageURL: URL { helper.url }

    /// What the pages show about the app, as a JavaScript object
    var pageState: String {
        let state = PageState(
            tablet: .init(on: tablet.on, window: tablet.window, status: tablet.status, mirrorH: tablet.mirrorH, mirrorV: tablet.mirrorV,
                          turns: tablet.turns, lag: tablet.lag),
            script: .init(show: prompter.show, speed: prompter.speed, size: prompter.size, playing: prompter.playing,
                          position: prompter.position, since: prompter.since.timeIntervalSince1970 * 1000, pace: prompter.pace),
            recording: recording.map { $0.timeIntervalSince1970 * 1000 }, recordTo: recordTo, problem: notice,
            picture: picture, cards: cards, microphones: microphones, microphone: chosenMicrophone ?? "",
            selfView: selfViewOpen, login: login, hotkeys: shortcuts, updates: updates)
        guard let data = try? JSONEncoder().encode(state) else { return "{}" }
        return String(decoding: data, as: UTF8.self)
    }

    private var chosenMicrophone: String? {
        if microphone == "" { return nil }
        return microphones.first { $0.id == microphone }?.id ?? AVCaptureDevice.default(for: .audio)?.uniqueID
    }

    init() {
        let environment = ProcessInfo.processInfo.environment
        let port = environment["A6000_PORT"].flatMap(UInt16.init) ?? 6331
        let framePort = environment["A6000_FRAMES"].flatMap(UInt16.init) ?? 6332
        shortcuts = hotkeys.keys
        helper = Helper(port: port)
        server = FrameServer(port: framePort, pageOrigin: "http://127.0.0.1:\(port)")
        tablet = Tablet(server: server)
        server.show(prompter)
        updater.isBusy = { [unowned self] in isRecording || isChangingCamera }
    }

    func start() {
        updater.start()
        hotkeys.start([
            "photo": { [unowned self] in Task { await self.send("shutter") } },
            "record": { [unowned self] in record() },
            "script": { [unowned self] in change { $0.toggle() } },
            "selfView": { [unowned self] in selfView.toggle() },
            "look": { [unowned self] in Task { await self.send("wear") } },
        ])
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
                refresh()
                try? await Task.sleep(for: .seconds(1))
            }
        }
    }

    private func refresh() {
        tablet.refreshLag()
        picture = server.capture.picture
        cards = Device.cards
        if updater.isAvailable { updates = updater.isAutomatic }       // also set in Sparkle's own window
        microphones = Device.microphones
        recording = recorder.since
        if !recorder.problem.isEmpty { notice = recorder.problem }
        if let warning = battery.check(camera.battery) { notice = warning }
        if prompter.playing && prompter.now >= 1 { change { $0.settle() } }
        // A sleeping display in the middle of a recording or a talk helps nobody
        let busy = isRecording || isChangingCamera || tablet.on || tablet.window || selfViewOpen
        if busy, awake == nil {
            awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleDisplaySleepDisabled], reason: "The camera is in use")
        } else if !busy, let awake {
            ProcessInfo.processInfo.endActivity(awake)
            self.awake = nil
        }
    }

    /// Finishes a recording first, so that its file can be opened
    func finish(then done: @escaping @Sendable () -> Void) {
        recorder.stop(done: done)
    }

    func stop() {
        tablet.stop()
        helper.stop()
    }

    func handle(_ message: Message, in window: NSWindow?, openWindow: () -> Void) {
        let text = message.text ?? ""
        switch message.name {
        case "tablet": tablet.toggle()
        case "prompterWindow": prompterWindow.toggle()
        case "mirrorH": tablet.mirrorH.toggle()
        case "mirrorV": tablet.mirrorV.toggle()
        case "rotate": tablet.turns = (tablet.turns + 1) % 4
        case "script": change { $0.settle(); $0.text = text }
        case "show": if let show = Prompter.Show(rawValue: text) { change { $0.show = show } }
        case "speed": if let number = message.number { change { $0.settle(); $0.speed = min(400, max(20, number)) } }
        case "size": if let number = message.number { change { $0.size = min(20, max(2, number)) } }
        case "play": change { $0.toggle() }
        case "seek": if let number = message.number { change { $0.position = min(1, max(0, number)); $0.since = .now } }
        case "record": record()
        case "recordTo" where ["mac", "camera"].contains(text):
            recordTo = text
            UserDefaults.standard.set(text, forKey: "recordTo")
        case "microphone":
            microphone = text
            UserDefaults.standard.set(text, forKey: "microphone")
        case "card":
            UserDefaults.standard.set(text, forKey: "card")
            server.capture.restart()
        case "selfView": selfView.toggle()
        case "login": toggleLogin()
        case "hotkey":
            let words = text.split(separator: " ").map(String.init)
            guard words.count == 2 else { break }
            notice = hotkeys.set(words[0], to: words[1]) ? "" : "macOS does not accept ⌃⌥\(words[1]). Another app may use it."
            shortcuts = hotkeys.keys
        case "checkUpdates": updater.check()
        case "updates":
            updater.isAutomatic.toggle()
            if updater.isAvailable { updates = updater.isAutomatic }
        case "trash": trash(text)
        case "chooseFolder": chooseFolder(for: window)
        case "drag": if let event = NSApp.currentEvent { window?.performDrag(with: event) }
        case "zoom": window?.performZoom(nil)
        case "open":
            openWindow()
            NSApp.activate()
        case "quit": NSApp.terminate(nil)
        default: break
        }
    }

    private func change(_ edit: (inout Prompter) -> Void) {
        edit(&prompter)
        server.show(prompter)
        var saved = prompter
        saved.playing = false
        if let data = try? JSONEncoder().encode(saved) { UserDefaults.standard.set(data, forKey: "prompter") }
    }

    private static func savedPrompter() -> Prompter {
        UserDefaults.standard.data(forKey: "prompter").flatMap { try? JSONDecoder().decode(Prompter.self, from: $0) } ?? Prompter()
    }

    private func record() {
        notice = ""
        if recorder.active {
            recorder.stop()
            recording = nil
        } else if recordTo == "camera" {
            let on = camera.recording != true
            Task { await send("movie", ["on": on]) }
        } else {
            Task {
                let sound = if let id = chosenMicrophone, await AVCaptureDevice.requestAccess(for: .audio) { id } else { String?.none }
                if chosenMicrophone != nil, sound == nil {
                    notice = "Recording without sound. Allow the microphone in System Settings > Privacy & Security > Microphone."
                }
                guard server.capture.frame() != nil else {
                    notice = server.capture.problem
                    return
                }
                recorder.start(in: folder, microphone: sound)
                recording = recorder.since
            }
        }
    }

    private var folder: URL {
        camera.folder.map { URL(filePath: $0) } ?? URL.picturesDirectory.appending(path: "A6000")
    }

    private func send(_ action: String, _ body: some Encodable & Sendable = [String: Bool]()) async {
        notice = await helper.post(action, body) ?? ""
        camera = await helper.state()
    }

    private func chooseFolder(for window: NSWindow?) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.directoryURL = folder
        panel.prompt = "Save Photos Here"
        Task {
            let answer = if let window { await panel.beginSheetModal(for: window) } else { await panel.begin() }
            guard answer == .OK, let url = panel.url else { return }
            await send("folder", ["path": url.path])
        }
    }

    private func toggleLogin() {
        do {
            if login { try SMAppService.mainApp.unregister() } else { try SMAppService.mainApp.register() }
        } catch {
            notice = "macOS did not accept the change: \(error.localizedDescription)"
        }
        login = SMAppService.mainApp.status == .enabled
    }

    /// Only files directly in the photo folder, and only into the Trash
    private func trash(_ name: String) {
        guard !name.isEmpty, !name.hasPrefix("."), !name.contains("/") else { return }
        do {
            try FileManager.default.trashItem(at: folder.appending(path: name), resultingItemURL: nil)
        } catch {
            notice = "\(name) could not be moved to the Trash: \(error.localizedDescription)"
        }
    }
}
