import AVFoundation
import CoreImage
import Synchronization

/// The HDMI capture card. It runs only while somebody asks for pictures.
nonisolated final class Capture: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate, @unchecked Sendable {
    private let latest = Mutex<Frame?>(nil)
    private let failure = Mutex("Looking for the capture card ...")
    private let current = Mutex(Picture())
    let recorder = Recorder()
    private let queue = DispatchQueue(label: "capture")
    private let testPattern = ProcessInfo.processInfo.environment["A6000_TEST_PATTERN"] != nil

    // Only used on `queue`
    private var session: AVCaptureSession?
    private var device: AVCaptureDevice?
    private var lastAsked = ContinuousClock.now
    private var lastStart: ContinuousClock.Instant?
    private var timer: DispatchSourceTimer?
    private var count = 0
    private var countBefore = 0

    /// Why there is no picture
    var problem: String { failure.withLock { $0 } }

    var picture: Picture { current.withLock { $0 } }

    /// The newest picture; asking keeps the capture card running
    func frame() -> Frame? {
        if testPattern { return TestPattern.frame() }
        queue.async { self.wake() }
        guard let frame = latest.withLock({ $0 }), frame.age < 2 else { return nil }
        return frame
    }

    /// Another card was picked: open it with the next question for a picture
    func restart() {
        queue.async { self.close() }
    }

    private func wake() {
        lastAsked = .now
        if session != nil || lastStart.map({ $0.duration(to: .now) < .seconds(2) }) == true { return }
        lastStart = .now
        start()
    }

    private func start() {
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized: break
        case .notDetermined:
            AVCaptureDevice.requestAccess(for: .video) { _ in }
            return report("Allow camera access to see the capture card.")
        default:
            return report("Camera access is off. Turn it on in System Settings > Privacy & Security > Camera, then open the app again.")
        }
        let devices = AVCaptureDevice.DiscoverySession(deviceTypes: [.external], mediaType: .video, position: .unspecified).devices
        let picked = UserDefaults.standard.string(forKey: "card")
        guard let device = devices.first(where: { $0.uniqueID == picked }) ?? devices.first(where: {
            $0.localizedName.range(of: "hdmi|capture|cam link|usb.?video|usb3", options: [.regularExpression, .caseInsensitive]) != nil
        }) else {
            return report("No HDMI capture card found. Connect it.")
        }

        let session = AVCaptureSession()
        if session.canSetSessionPreset(.hd1920x1080) { session.sessionPreset = .hd1920x1080 }
        let output = AVCaptureVideoDataOutput()
        output.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange]
        output.alwaysDiscardsLateVideoFrames = true
        output.setSampleBufferDelegate(self, queue: queue)
        guard let input = try? AVCaptureDeviceInput(device: device), session.canAddInput(input), session.canAddOutput(output) else {
            return report("The capture card cannot be opened. Unplug it and plug it in again.")
        }
        session.addInput(input)
        session.addOutput(output)
        session.startRunning()
        self.session = session
        self.device = device
        current.withLock { $0 = Picture(name: device.localizedName, id: device.uniqueID) }
        report("Waiting for the picture from the capture card ...")

        let timer = DispatchSource.makeTimerSource(queue: queue)
        timer.schedule(deadline: .now() + 1, repeating: 1)
        timer.setEventHandler { [weak self] in self?.check() }
        timer.resume()
        self.timer = timer
    }

    /// Stops the card when nobody looks, and lets it be found again after it was unplugged
    private func check() {
        let frames = count - countBefore
        countBefore = count
        current.withLock { $0.fps = frames }
        let idle = lastAsked.duration(to: .now) > .seconds(3) && !recorder.active
        guard idle || device?.isConnected != true else { return }
        close()
    }

    private func close() {
        recorder.stop()
        session?.stopRunning()
        session = nil
        device = nil
        timer?.cancel()
        timer = nil
        latest.withLock { $0 = nil }
        current.withLock { $0 = Picture() }
        lastStart = nil
    }

    private func report(_ text: String) {
        failure.withLock { $0 = text }
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        guard let buffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
        count += 1
        let frame = Frame(image: CIImage(cvPixelBuffer: buffer), number: count,
                          time: CMSampleBufferGetPresentationTimeStamp(sampleBuffer))
        latest.withLock { $0 = frame }
        if count % 25 == 1 {
            current.withLock { ($0.width, $0.height) = (CVPixelBufferGetWidth(buffer), CVPixelBufferGetHeight(buffer)) }
        }
        recorder.add(video: sampleBuffer)
    }
}
