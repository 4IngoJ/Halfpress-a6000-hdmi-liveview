/// The part of /api/state the menu bar icon needs
nonisolated struct CameraState: Decodable, Sendable {
    var connected = false
    var recording: Bool?
    var message: String?
}
