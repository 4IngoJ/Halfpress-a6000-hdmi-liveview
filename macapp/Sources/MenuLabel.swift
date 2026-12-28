import SwiftUI

/// The menu bar icon shows the camera's state at a glance.
struct MenuLabel: View {
    let model: AppModel

    var body: some View {
        if model.camera.recording == true {
            Label("A6000, recording", systemImage: "record.circle.fill").labelStyle(.iconOnly)
        } else if model.camera.connected {
            Label("A6000, camera connected", systemImage: "camera.fill").labelStyle(.iconOnly)
        } else {
            Label("A6000, no camera", systemImage: "camera").labelStyle(.iconOnly)
        }
    }
}
