import Foundation

nonisolated struct HelperError: LocalizedError {
    let text: String
    var errorDescription: String? { text }
}
