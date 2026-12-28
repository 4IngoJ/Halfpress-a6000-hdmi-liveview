import AppKit
import SwiftUI

/// The self-view, which floats above every app, and the teleprompter display for a second screen.
final class PageWindow: NSObject, NSWindowDelegate {
    private var window: NSWindow?
    private let name: String
    private let floating: Bool
    private let content: () -> AnyView
    private let onChange: (Bool) -> Void

    init(name: String, floating: Bool, content: @escaping () -> AnyView, onChange: @escaping (Bool) -> Void) {
        self.name = name
        self.floating = floating
        self.content = content
        self.onChange = onChange
    }

    func toggle() {
        if let window { return window.close() }
        let style: NSWindow.StyleMask = floating ? [.titled, .closable, .resizable, .fullSizeContentView, .nonactivatingPanel]
                                                 : [.titled, .closable, .resizable, .miniaturizable, .fullSizeContentView]
        let new = NSPanel(contentRect: NSRect(x: 0, y: 0, width: floating ? 400 : 960, height: floating ? 225 : 540),
                          styleMask: style, backing: .buffered, defer: false)
        new.title = name
        new.titleVisibility = .hidden
        new.titlebarAppearsTransparent = true
        new.isReleasedWhenClosed = false
        new.hidesOnDeactivate = false
        new.backgroundColor = .black
        new.contentView = NSHostingView(rootView: content().ignoresSafeArea())
        if floating {
            new.level = .floating
            new.contentAspectRatio = NSSize(width: 16, height: 9)
            new.contentMinSize = NSSize(width: 240, height: 135)
            new.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
            for button in [NSWindow.ButtonType.miniaturizeButton, .zoomButton] { new.standardWindowButton(button)?.isHidden = true }
            if let screen = NSScreen.main?.visibleFrame { new.setFrameOrigin(NSPoint(x: screen.maxX - 424, y: screen.maxY - 249)) }
        } else {
            new.isFloatingPanel = false
            new.collectionBehavior = [.fullScreenPrimary]
            new.center()
        }
        new.setFrameAutosaveName(name)
        new.delegate = self
        new.makeKeyAndOrderFront(nil)
        window = new
        onChange(true)
    }

    func windowWillClose(_ notification: Notification) {
        window?.contentView = nil
        window = nil
        onChange(false)
    }
}
