import Foundation

/// What the pages show about the app
nonisolated struct PageState: Encodable, Sendable {
    struct Tablet: Encodable, Sendable {
        let on: Bool
        let window: Bool
        let status: String
        let mirrorH: Bool
        let mirrorV: Bool
        let turns: Int
        let lag: Int
    }

    struct Script: Encodable, Sendable {
        let show: Prompter.Show
        let speed: Double
        let size: Double
        let playing: Bool
        let position: Double
        let since: Double       // milliseconds since 1970
        let pace: Double
    }

    let tablet: Tablet
    let script: Script
    let recording: Double?      // since when, milliseconds since 1970
    let recordTo: String
    let problem: String
    let picture: Picture
    let cards: [Device]
    let microphones: [Device]
    let microphone: String
    let selfView: Bool
    let login: Bool
    let hotkeys: [String: String]       // the letter or number for each, with Control and Option
    let updates: Bool?          // looks for new versions by itself, nil if this app cannot
}
