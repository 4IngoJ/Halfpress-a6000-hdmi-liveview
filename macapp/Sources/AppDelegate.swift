import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    let model = AppModel()

    func applicationDidFinishLaunching(_ notification: Notification) {
        model.start()
    }

    // The menu bar icon stays when the window is closed
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard model.hasUnsavedPhoto else { return finish() }
        let alert = NSAlert()
        alert.messageText = "A photo is not saved yet"
        alert.informativeText = "The camera has no other copy. Free up disk space first, then quit."
        alert.addButton(withTitle: "Keep running")
        alert.addButton(withTitle: "Quit and lose the photo")
        return alert.runModal() == .alertFirstButtonReturn ? .terminateCancel : finish()
    }

    private func finish() -> NSApplication.TerminateReply {
        model.finish { Task { @MainActor in NSApp.reply(toApplicationShouldTerminate: true) } }
        return .terminateLater
    }

    func applicationWillTerminate(_ notification: Notification) {
        model.stop()
    }
}
