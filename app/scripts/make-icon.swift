// Draws Resources/AppIcon.icns from the TBN logo. Run from the app folder: swift scripts/make-icon.swift
import AppKit

let folder = URL(fileURLWithPath: "build/AppIcon.iconset")
try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
guard let logo = NSImage(contentsOfFile: "../motion/public/brand/tbn-logo-cream.png") else { fatalError("The TBN logo is missing") }

for (points, scale) in [(16, 1), (16, 2), (32, 1), (32, 2), (128, 1), (128, 2), (256, 1), (256, 2), (512, 1), (512, 2)] {
    let size = CGFloat(points * scale)
    guard let image = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: Int(size), pixelsHigh: Int(size), bitsPerSample: 8, samplesPerPixel: 4,
        hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)
    else { continue }
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: image)
    NSGraphicsContext.current?.imageInterpolation = .high
    let tile = NSRect(x: size * 0.1, y: size * 0.1, width: size * 0.8, height: size * 0.8)
    NSBezierPath(roundedRect: tile, xRadius: size * 0.18, yRadius: size * 0.18).addClip()
    NSColor(srgbRed: 0.078, green: 0.118, blue: 0.275, alpha: 1).setFill(); tile.fill()
    // the timeline: three shots under the logo, the middle one picked
    let greens = [(0.0, 0.26), (0.28, 0.44), (0.74, 0.26)]
    for (k, cut) in greens.enumerated() {
        (k == 1 ? NSColor(srgbRed: 0.255, green: 0.690, blue: 0.431, alpha: 1) : NSColor(srgbRed: 0.18, green: 0.235, blue: 0.47, alpha: 1)).setFill()
        let wide = tile.width * 0.72
        NSBezierPath(roundedRect: NSRect(x: tile.midX - wide / 2 + wide * cut.0, y: tile.minY + tile.height * 0.13, width: wide * cut.1, height: tile.height * 0.12),
                     xRadius: size * 0.02, yRadius: size * 0.02).fill()
    }
    let high = tile.height * 0.46, wide = high * logo.size.width / logo.size.height
    logo.draw(in: NSRect(x: tile.midX - wide / 2, y: tile.minY + tile.height * 0.36, width: wide, height: high))
    NSGraphicsContext.restoreGraphicsState()
    try image.representation(using: .png, properties: [:])?.write(to: folder.appendingPathComponent("icon_\(points)x\(points)\(scale == 2 ? "@2x" : "").png"))
}
