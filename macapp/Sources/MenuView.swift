import SwiftUI

struct MenuView: View {
    let model: AppModel

    var body: some View {
        RemoteView(model: model, view: "menu")
            .frame(width: 360, height: 440)
            .background(.black)
            .preferredColorScheme(.dark)
    }
}
