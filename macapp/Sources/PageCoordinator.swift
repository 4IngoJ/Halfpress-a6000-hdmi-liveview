import UniformTypeIdentifiers
import WebKit

final class PageCoordinator: NSObject, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    private let url: URL
    private var pushed = ""
    var state: String
    var onMessage: (Message, NSWindow?) -> Void

    init(url: URL, state: String, onMessage: @escaping (Message, NSWindow?) -> Void) {
        self.url = url
        self.state = state
        self.onMessage = onMessage
    }

    func push(to view: WKWebView) {
        guard state != pushed else { return }
        pushed = state
        view.evaluateJavaScript("window.appState?.(\(state))", completionHandler: nil)
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        // Only the camera program's own page may talk to the app
        guard message.frameInfo.securityOrigin.host == url.host(), let request = Message(message.body) else { return }
        if request.name == "hello", let view = message.webView {
            pushed = ""
            push(to: view)
        } else {
            onMessage(request, message.webView?.window)
        }
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        guard let target = action.request.url else { return .cancel }
        if target.host() == url.host() && target.port == url.port { return .allow }
        // A clicked link to a web site opens in the browser, never in the app
        if action.navigationType == .linkActivated && target.scheme == "https" { NSWorkspace.shared.open(target) }
        return .cancel
    }

    /// "Add LUT files" on the page
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo) async -> [URL]? {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.allowedContentTypes = [UTType(filenameExtension: "cube") ?? .data]
        let answer = if let window = webView.window { await panel.beginSheetModal(for: window) } else { await panel.begin() }
        return answer == .OK ? panel.urls : nil
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: any Error) {
        Task {
            try? await Task.sleep(for: .seconds(1))
            webView.load(URLRequest(url: url))
        }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        webView.load(URLRequest(url: url))
    }
}
