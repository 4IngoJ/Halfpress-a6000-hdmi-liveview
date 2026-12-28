import SwiftUI

struct MainView: View {
    let model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            // Room for the window buttons, and a handle to move the window
            Color.ink
                .frame(height: 28)
                .gesture(WindowDragGesture())
            RemoteView(model: model, compact: false)
        }
        .ignoresSafeArea()
        .frame(minWidth: 760, minHeight: 560)
        .background(Color.ink)
        .preferredColorScheme(.dark)
    }
}
