import SwiftUI

struct MenuView: View {
    let model: AppModel

    var body: some View {
        RemoteView(model: model, compact: true)
            .frame(width: 340, height: 760)
            .background(Color.ink)
            .preferredColorScheme(.dark)
    }
}
