import SwiftUI

@main
struct A6000App: App {
    @NSApplicationDelegateAdaptor private var delegate: AppDelegate

    var body: some Scene {
        Window("Halfpress", id: "main") {
            MainView(model: delegate.model)
        }
        .windowStyle(.hiddenTitleBar)
        .defaultSize(width: 1360, height: 765)
        .commands {
            CommandGroup(after: .appInfo) {
                if delegate.model.updater.isAvailable {
                    Button("Check for Updates…", action: delegate.model.updater.check)
                }
            }
        }

        MenuBarExtra {
            MenuView(model: delegate.model)
        } label: {
            MenuLabel(model: delegate.model)
        }
        .menuBarExtraStyle(.window)
    }
}
