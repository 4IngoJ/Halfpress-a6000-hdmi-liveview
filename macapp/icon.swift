// Draws the app icon: swift icon.swift out.png
import AppKit

let size = 1024
let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8,
                              samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                              colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
let teal = NSColor(red: 0.37, green: 0.9, blue: 0.82, alpha: 1)

let tile = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 186, yRadius: 186)
NSColor(white: 0.05, alpha: 1).setFill()
tile.fill()
NSColor(white: 1, alpha: 0.12).setStroke()
tile.lineWidth = 4
tile.stroke()

// The lens
func circle(_ radius: CGFloat) -> NSBezierPath {
    NSBezierPath(ovalIn: NSRect(x: 512 - radius, y: 512 - radius, width: 2 * radius, height: 2 * radius))
}
let ring = circle(232)
ring.lineWidth = 34
let glow = NSShadow()
glow.shadowColor = teal.withAlphaComponent(0.7)
glow.shadowBlurRadius = 70
NSGraphicsContext.saveGraphicsState()
glow.set()
teal.setStroke()
ring.stroke()
NSGraphicsContext.restoreGraphicsState()
NSColor(white: 0.12, alpha: 1).setFill()
circle(168).fill()
NSColor.black.setFill()
circle(92).fill()
NSColor.white.setFill()
NSBezierPath(ovalIn: NSRect(x: 552, y: 552, width: 46, height: 46)).fill()

try bitmap.representation(using: .png, properties: [:])!.write(to: URL(filePath: CommandLine.arguments[1]))
