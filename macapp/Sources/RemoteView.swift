import SwiftUI

/// A page once the camera program runs; before that, what is going on.
struct RemoteView: View {
    let model: AppModel
    /// Which view of the page: "" is the whole app, "menu" the menu bar, "float" the self-view
    var view = ""

    @Environment(\.openWindow) private var openWindow

    var body: some View {
        if let problem = model.problem {
            ContentUnavailableView {
                Label("The camera program did not start", systemImage: "exclamationmark.triangle")
            } description: {
                Text(problem)
            } actions: {
                Button("Quit", action: quit)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if model.ready {
            PageView(url: view.isEmpty ? model.pageURL : model.pageURL.appending(queryItems: [URLQueryItem(name: "view", value: view)]),
                     framePort: model.server.port, state: model.pageState) { message, window in
                model.handle(message, in: window) { openWindow(id: "main") }
            }
        } else {
            ProgressView()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    private func quit() {
        NSApp.terminate(nil)
    }
}
