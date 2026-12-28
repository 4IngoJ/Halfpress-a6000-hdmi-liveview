import CoreImage

/// How the picture is shown on the tablet under the teleprompter glass
nonisolated struct Display: Equatable, Sendable {
    var on = false
    var mirrorH = false
    var mirrorV = false
    var turns = 0

    func apply(to image: CIImage) -> CIImage {
        var result = image.oriented([.up, .right, .down, .left][turns % 4])
        if mirrorH { result = result.oriented(.upMirrored) }
        if mirrorV { result = result.oriented(.downMirrored) }
        return result
    }
}
