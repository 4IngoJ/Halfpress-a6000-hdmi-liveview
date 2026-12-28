import SwiftUI

/// The page once the camera program runs; before that, what is going on.
struct RemoteView: View {
    let model: AppModel
    let compact: Bool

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
        } else if model.ready {
            PageView(url: compact ? model.pageURL.appending(queryItems: [URLQueryItem(name: "menu", value: "1")]) : model.pageURL,
                     framePort: model.server.port, state: model.pageState) { message in
                model.handle(message) { openWindow(id: "main") }
            }
        } else {
            ProgressView("Starting ...")
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    private func quit() {
        NSApp.terminate(nil)
    }
}
