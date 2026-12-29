import SwiftUI
import WebKit

/// The remote control page. SwiftUI's WebView has no way to receive messages from the page, hence WKWebView.
struct PageView: NSViewRepresentable {
    let url: URL
    let framePort: UInt16
    let state: String
    let onMessage: (Message, NSWindow?) -> Void

    func makeCoordinator() -> PageCoordinator {
        PageCoordinator(url: url, state: state, onMessage: onMessage)
    }

    func makeNSView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        let system = ProcessInfo.processInfo.operatingSystemVersion
        let script = WKUserScript(source: "window.APP = { frames: \(framePort), version: '\(Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "")', macOS: '\(system.majorVersion).\(system.minorVersion)' }", injectionTime: .atDocumentStart, forMainFrameOnly: true)
        configuration.userContentController.addUserScript(script)
        configuration.userContentController.add(context.coordinator, name: "app")
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = context.coordinator
        view.uiDelegate = context.coordinator
        view.underPageBackgroundColor = .black
        view.load(URLRequest(url: url))
        return view
    }

    func updateNSView(_ view: WKWebView, context: Context) {
        context.coordinator.onMessage = onMessage
        context.coordinator.state = state
        context.coordinator.push(to: view)
    }
}
