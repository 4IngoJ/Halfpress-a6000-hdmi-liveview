// Draws the app icon: the Halfpress mark in white on black. Usage: swift icon.swift ../ui/mark.svg out.png
import AppKit

let size = 1024.0
let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size), pixelsHigh: Int(size), bitsPerSample: 8, samplesPerPixel: 4,
                              hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
let context = NSGraphicsContext(bitmapImageRep: bitmap)!
NSGraphicsContext.current = context

let mark = NSImage(contentsOf: URL(filePath: CommandLine.arguments[1]))!
let area = NSRect(x: 182, y: 182, width: 660, height: 660)
context.cgContext.beginTransparencyLayer(auxiliaryInfo: nil)
mark.draw(in: area)
NSColor.white.set()
area.fill(using: .sourceIn)
context.cgContext.endTransparencyLayer()

let plate = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 186, yRadius: 186)
context.compositingOperation = .destinationOver
NSColor(white: 1, alpha: 0.16).setStroke()
plate.lineWidth = 4
plate.stroke()
NSColor.black.setFill()
plate.fill()

try bitmap.representation(using: .png, properties: [:])!.write(to: URL(filePath: CommandLine.arguments[2]))
