import SwiftUI

/// The menu bar icon shows the camera's state at a glance.
struct MenuLabel: View {
    let model: AppModel

    var body: some View {
        if model.isRecording {
            Label("Halfpress, recording", systemImage: "record.circle.fill").labelStyle(.iconOnly)
        } else if model.camera.connected {
            Label("Halfpress, camera connected", systemImage: "camera.fill").labelStyle(.iconOnly)
        } else {
            Label("Halfpress, no camera", systemImage: "camera").labelStyle(.iconOnly)
        }
    }
}
