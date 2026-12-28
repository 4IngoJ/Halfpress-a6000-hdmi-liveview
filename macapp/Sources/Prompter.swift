import Foundation

/// The teleprompter: what it shows and how far the text has moved. The Mac keeps the time, the displays follow it.
nonisolated struct Prompter: Codable, Sendable {
    enum Show: String, Codable { case picture, script, both }

    var show = Show.picture
    var text = ""
    var speed = 130.0       // words per minute
    var size = 7.0          // letter height in percent of the display's width
    var playing = false
    var position = 0.0      // 0 is the start of the text, 1 its end
    var since = Date.now    // when `position` was right

    private var words: Int { text.split(whereSeparator: \.isWhitespace).count }
    /// Share of the text per second
    var pace: Double { words == 0 ? 0 : speed / 60 / Double(words) }
    var now: Double { min(1, position + (playing ? Date.now.timeIntervalSince(since) * pace : 0)) }

    /// Continues from where the text is right now
    mutating func settle() {
        position = now
        since = .now
        if position >= 1 { playing = false }
    }

    mutating func toggle() {
        settle()
        if !playing && position >= 1 { position = 0 }
        playing.toggle()
    }
}
