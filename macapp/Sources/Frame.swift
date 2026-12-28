import CoreImage
import CoreMedia

nonisolated struct Frame: Sendable {
    let image: CIImage
    let number: Int
    let time: CMTime

    /// Seconds since the capture card delivered it
    var age: Double { (CMClockGetTime(CMClockGetHostTimeClock()) - time).seconds }
}
