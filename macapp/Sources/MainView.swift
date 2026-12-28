import SwiftUI

struct MainView: View {
    let model: AppModel

    var body: some View {
        RemoteView(model: model)
            .ignoresSafeArea()
            .frame(minWidth: 900, minHeight: 560)
            .background(.black)
            .preferredColorScheme(.dark)
    }
}
