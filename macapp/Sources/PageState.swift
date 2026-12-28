nonisolated struct PageState: Encodable, Sendable {
    let on: Bool
    let status: String
    let mirrorH: Bool
    let mirrorV: Bool
    let turns: Int
    let lag: Int
}
