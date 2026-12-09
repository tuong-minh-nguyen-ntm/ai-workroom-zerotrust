import Foundation
import ScreenCaptureKit
import CoreImage
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers

final class Locked30FPSStreamer: NSObject, SCStreamOutput, SCStreamDelegate {
    private let ciContext = CIContext(options: [
        .useSoftwareRenderer: false,
        .cacheIntermediates: false
    ])
    private let quality: CGFloat
    private let fps: Int
    private let frameLock = NSLock()
    private let writeLock = NSLock()
    private var latestJPEG: Data?
    private var stream: SCStream?
    private var ticker: DispatchSourceTimer?
    private let colorSpace = CGColorSpaceCreateDeviceRGB()

    init(fps: Int, quality: CGFloat) {
        self.fps = max(10, min(60, fps))
        self.quality = quality
        super.init()
    }

    func start(maxWidth: Int) async throws {
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        guard let display = content.displays.first else {
            fputs("No display found\n", stderr)
            exit(1)
        }

        let aspect = Double(display.height) / max(1.0, Double(display.width))
        let outW = min(maxWidth, display.width)
        let outH = max(2, Int((Double(outW) * aspect).rounded()) & ~1)

        let filter = SCContentFilter(display: display, excludingWindows: [])
        let config = SCStreamConfiguration()
        config.width = outW
        config.height = outH
        config.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(fps))
        config.showsCursor = true
        config.queueDepth = 5
        config.pixelFormat = kCVPixelFormatType_32BGRA

        // Seed Frame 0 immediately so static desktops emit a frame within <80ms without waiting for pixel movement
        if #available(macOS 14.0, *) {
            if let cgImg = try? await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config) {
                let ciImg = CIImage(cgImage: cgImg)
                if let jpeg0 = ciContext.jpegRepresentation(
                    of: ciImg,
                    colorSpace: colorSpace,
                    options: [kCGImageDestinationLossyCompressionQuality as CIImageRepresentationOption: quality]
                ) {
                    storeSeedFrame(jpeg0)
                    emitLatestFrame()
                }
            }
        }

        let s = SCStream(filter: filter, configuration: config, delegate: self)
        let captureQueue = DispatchQueue(label: "workroom.scstream.video", qos: .userInteractive)
        try s.addStreamOutput(self, type: .screen, sampleHandlerQueue: captureQueue)
        self.stream = s
        try await s.startCapture()

        // Locked 30 FPS output pacer so the stream stays strictly at 30 FPS even on static or lightly changing frames
        let emitQueue = DispatchQueue(label: "workroom.scstream.pacer", qos: .userInteractive)
        let intervalNs = Int(1_000_000_000 / self.fps)
        let timer = DispatchSource.makeTimerSource(queue: emitQueue)
        timer.schedule(deadline: .now(), repeating: .nanoseconds(intervalNs), leeway: .milliseconds(1))
        timer.setEventHandler { [weak self] in
            self?.emitLatestFrame()
        }
        self.ticker = timer
        timer.resume()
    }

    private func storeSeedFrame(_ data: Data) {
        frameLock.lock()
        latestJPEG = data
        frameLock.unlock()
    }

    private func emitLatestFrame() {
        frameLock.lock()
        let data = latestJPEG
        frameLock.unlock()
        guard let jpegData = data, !jpegData.isEmpty else { return }

        writeLock.lock()
        var len = UInt32(jpegData.count).bigEndian
        let header = Data(bytes: &len, count: 4)
        FileHandle.standardOutput.write(header)
        FileHandle.standardOutput.write(jpegData)
        writeLock.unlock()
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen,
              sampleBuffer.isValid,
              let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }

        autoreleasepool {
            let ciImage = CIImage(cvPixelBuffer: pixelBuffer)
            guard let jpegData = ciContext.jpegRepresentation(
                of: ciImage,
                colorSpace: colorSpace,
                options: [kCGImageDestinationLossyCompressionQuality as CIImageRepresentationOption: quality]
            ) else { return }

            frameLock.lock()
            latestJPEG = jpegData
            frameLock.unlock()
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        fputs("SCStream stopped: \(error.localizedDescription)\n", stderr)
        exit(1)
    }
}

let args = CommandLine.arguments
let maxW = args.count > 1 ? (Int(args[1]) ?? 960) : 960
let fps = args.count > 2 ? (Int(args[2]) ?? 30) : 30
let qual = args.count > 3 ? (Double(args[3]) ?? 0.44) : 0.44

setvbuf(stdout, nil, _IONBF, 0)
let streamer = Locked30FPSStreamer(fps: fps, quality: CGFloat(qual))
Task {
    do {
        try await streamer.start(maxWidth: maxW)
    } catch {
        fputs("Failed to start ScreenCaptureKit: \(error.localizedDescription)\n", stderr)
        exit(1)
    }
}
RunLoop.main.run()
