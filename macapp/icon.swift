// Draws the app icon: a shutter button, pressed halfway. Usage: swift icon.swift out.png
import AppKit

let size = 1024.0
let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size), pixelsHigh: Int(size), bitsPerSample: 8, samplesPerPixel: 4,
                              hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)

NSColor.black.setFill()
let plate = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 186, yRadius: 186)
plate.fill()
NSColor(white: 1, alpha: 0.16).setStroke()
plate.lineWidth = 4
plate.stroke()

func circle(_ radius: Double) -> NSBezierPath {
    NSBezierPath(ovalIn: NSRect(x: size / 2 - radius, y: size / 2 - radius, width: 2 * radius, height: 2 * radius))
}
NSColor.white.setStroke()
let ring = circle(262)
ring.lineWidth = 34
ring.stroke()
NSColor.white.setFill()
let half = NSBezierPath()
half.appendArc(withCenter: NSPoint(x: size / 2, y: size / 2), radius: 200, startAngle: 180, endAngle: 360)
half.fill()

try bitmap.representation(using: .png, properties: [:])!.write(to: URL(filePath: CommandLine.arguments[1]))
