import AVFoundation

/// A capture card or microphone as the pages list it
nonisolated struct Device: Encodable, Sendable {
    let id: String
    let name: String

    static var cards: [Device] {
        AVCaptureDevice.DiscoverySession(deviceTypes: [.external], mediaType: .video, position: .unspecified).devices
            .map { Device(id: $0.uniqueID, name: $0.localizedName) }
    }

    static var microphones: [Device] {
        AVCaptureDevice.DiscoverySession(deviceTypes: [.microphone, .external], mediaType: .audio, position: .unspecified).devices
            .map { Device(id: $0.uniqueID, name: $0.localizedName) }
    }
}
