import SwiftUI

/// The menu bar icon shows the camera's state at a glance: outline, filled, or filled with a dot while recording.
struct MenuLabel: View {
    let model: AppModel

    var body: some View {
        if model.isRecording {
            icon("recordTemplate", "Halfpress, recording")
        } else if model.camera.connected {
            icon("filledTemplate", "Halfpress, camera connected")
        } else {
            icon("outlineTemplate", "Halfpress, no camera")
        }
    }

    // Image("name") only looks in asset catalogs. The ending "Template" lets macOS colour the icon like its own.
    private func icon(_ name: String, _ description: String) -> some View {
        Label { Text(description) } icon: { Image(nsImage: Bundle.main.image(forResource: name) ?? NSImage()) }.labelStyle(.iconOnly)
    }
}
