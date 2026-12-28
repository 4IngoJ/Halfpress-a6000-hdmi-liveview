/// The part of /api/state the app itself needs
nonisolated struct CameraState: Decodable, Sendable {
    var connected = false
    var recording: Bool?
    var message: String?
    var folder: String?
}
