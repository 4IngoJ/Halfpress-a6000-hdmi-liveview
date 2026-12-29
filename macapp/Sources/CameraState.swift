/// The part of /api/state the app itself needs
nonisolated struct CameraState: Decodable, Sendable {
    var connected = false
    var recording: Bool?
    var battery: Int?       // percent, below 0 if the camera does not say
    var message: String?
    var folder: String?
    var setup: Setup?

    /// The one-time change of the camera's firmware
    struct Setup: Decodable, Sendable {
        var busy = false
    }
}
