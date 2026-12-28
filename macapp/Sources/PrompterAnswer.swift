/// What a teleprompter display gets
nonisolated struct PrompterAnswer: Encodable, Sendable {
    let version: Int
    let on: Bool
    let show: Prompter.Show
    let text: String
    let speed: Double
    let size: Double
    let playing: Bool
    let position: Double
    let pace: Double
    let mirrorH: Bool
    let mirrorV: Bool
    let turns: Int
}
