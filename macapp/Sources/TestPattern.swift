import AppKit
import CoreImage.CIFilterBuiltins
import CoreMedia

/// A picture with an obvious top and left, to check mirroring without a camera (A6000_TEST_PATTERN=1)
nonisolated enum TestPattern {
    private static let image: CIImage = {
        let size = CGRect(x: 0, y: 0, width: 1280, height: 720)
        let background = CIImage(color: CIColor(red: 0.13, green: 0.17, blue: 0.2)).cropped(to: size)
        let corner = CIImage(color: CIColor(red: 0.37, green: 0.9, blue: 0.82))
            .cropped(to: CGRect(x: 40, y: 560, width: 120, height: 120))
        let filter = CIFilter.attributedTextImageGenerator()
        filter.text = NSAttributedString(string: "Top left → right", attributes: [
            .font: NSFont.boldSystemFont(ofSize: 100), .foregroundColor: NSColor.white,
        ])
        let text = filter.outputImage?.transformed(by: CGAffineTransform(translationX: 200, y: 320)) ?? background
        return text.composited(over: corner.composited(over: background)).cropped(to: size)
    }()

    static func frame() -> Frame {
        let now = CMClockGetTime(CMClockGetHostTimeClock())
        return Frame(image: image, number: Int(now.seconds * 30), time: now)
    }
}
