import WebKit

final class PageCoordinator: NSObject, WKScriptMessageHandler, WKNavigationDelegate {
    private let url: URL
    var state: String
    var onMessage: (String) -> Void

    init(url: URL, state: String, onMessage: @escaping (String) -> Void) {
        self.url = url
        self.state = state
        self.onMessage = onMessage
    }

    func push(to view: WKWebView) {
        view.evaluateJavaScript("window.appState?.(\(state))", completionHandler: nil)
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        // Only the camera program's own page may talk to the app
        guard message.frameInfo.securityOrigin.host == url.host(), let text = message.body as? String else { return }
        if text == "hello", let view = message.webView { push(to: view) } else { onMessage(text) }
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        action.request.url?.host() == url.host() && action.request.url?.port == url.port ? .allow : .cancel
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
