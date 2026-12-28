import AVFoundation
import Synchronization

/// Records the capture card's picture and a microphone to a movie file on this Mac.
nonisolated final class Recorder: NSObject, AVCaptureAudioDataOutputSampleBufferDelegate, @unchecked Sendable {
    private struct Status {
        var since: Date?
        var level = 0
        var problem = ""
    }

    private let status = Mutex(Status())
    private let queue = DispatchQueue(label: "recorder")

    // Only used on `queue`
    private var target: URL?
    private var writer: AVAssetWriter?
    private var picture: AVAssetWriterInput?
    private var sound: AVAssetWriterInput?
    private var microphone: AVCaptureSession?

    var active: Bool { since != nil }
    var since: Date? { status.withLock { $0.since } }
    /// Loudness, 0 to 100
    var level: Int { status.withLock { $0.level } }
    var problem: String { status.withLock { $0.problem } }

    /// Starts with the next picture. `microphone` is a device id, nil for no sound.
    func start(in folder: URL, microphone id: String?) {
        guard !active else { return }
        status.withLock { $0 = Status(since: .now) }
        let name = "Movie " + Date.now.formatted(Date.VerbatimFormatStyle(
            format: "\(year: .defaultDigits)-\(month: .twoDigits)-\(day: .twoDigits) at \(hour: .twoDigits(clock: .twentyFourHour, hourCycle: .zeroBased)).\(minute: .twoDigits).\(second: .twoDigits)",
            timeZone: .current, calendar: .init(identifier: .gregorian))) + ".mov"
        queue.async {
            self.target = folder.appending(path: name)
            if let id { self.listen(to: id) }
        }
    }

    /// Finishes the file. `done` runs when it can be opened.
    func stop(done: (@Sendable () -> Void)? = nil) {
        queue.async {
            self.microphone?.stopRunning()
            let writer = self.writer
            self.picture?.markAsFinished()
            self.sound?.markAsFinished()
            (self.target, self.writer, self.picture, self.sound, self.microphone) = (nil, nil, nil, nil, nil)
            self.status.withLock { ($0.since, $0.level) = (nil, 0) }
            guard let writer, writer.status == .writing else { done?(); return }
            writer.finishWriting { done?() }
        }
    }

    func add(video sample: CMSampleBuffer) {
        guard active else { return }
        nonisolated(unsafe) let sample = sample
        queue.async {
            if self.writer == nil, let target = self.target { self.open(target, for: sample) }
            self.append(sample, to: self.picture)
        }
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput sample: CMSampleBuffer, from connection: AVCaptureConnection) {
        let decibels = connection.audioChannels.map(\.averagePowerLevel).max() ?? -60
        status.withLock { $0.level = Int(max(0, min(1, (decibels + 60) / 60)) * 100) }
        // The picture's times are host times; a microphone can run on its own clock
        guard let clock = microphone?.synchronizationClock else { return }
        let time = CMSyncConvertTime(CMSampleBufferGetPresentationTimeStamp(sample), from: clock, to: CMClockGetHostTimeClock())
        let timing = CMSampleTimingInfo(duration: CMSampleBufferGetDuration(sample).isValid ? CMTime(value: 1, timescale: 48000) : .invalid,
                                        presentationTimeStamp: time, decodeTimeStamp: .invalid)
        guard let shifted = try? CMSampleBuffer(copying: sample, withNewTiming: [timing]) else { return }
        append(shifted, to: sound)
    }

    private func append(_ sample: CMSampleBuffer, to input: AVAssetWriterInput?) {
        guard let writer, writer.status == .writing else {
            if writer?.status == .failed { fail(writer?.error) }
            return
        }
        if let input, input.isReadyForMoreMediaData { input.append(sample) }
    }

    private func open(_ target: URL, for sample: CMSampleBuffer) {
        guard let buffer = CMSampleBufferGetImageBuffer(sample) else { return }
        do {
            try FileManager.default.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
            let writer = try AVAssetWriter(outputURL: target, fileType: .mov)
            writer.movieFragmentInterval = CMTime(seconds: 5, preferredTimescale: 600)     // a crash loses 5 seconds, not the movie
            let picture = AVAssetWriterInput(mediaType: .video, outputSettings: [
                AVVideoCodecKey: AVVideoCodecType.hevc,
                AVVideoWidthKey: CVPixelBufferGetWidth(buffer), AVVideoHeightKey: CVPixelBufferGetHeight(buffer),
                AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: 20_000_000],
            ])
            picture.expectsMediaDataInRealTime = true
            writer.add(picture)
            if microphone != nil {
                let sound = AVAssetWriterInput(mediaType: .audio, outputSettings: [
                    AVFormatIDKey: kAudioFormatMPEG4AAC, AVSampleRateKey: 48000, AVNumberOfChannelsKey: 1, AVEncoderBitRateKey: 160_000,
                ])
                sound.expectsMediaDataInRealTime = true
                writer.add(sound)
                self.sound = sound
            }
            guard writer.startWriting() else { return fail(writer.error) }
            writer.startSession(atSourceTime: CMSampleBufferGetPresentationTimeStamp(sample))
            self.writer = writer
            self.picture = picture
        } catch {
            fail(error)
        }
    }

    private func listen(to id: String) {
        guard let device = AVCaptureDevice(uniqueID: id), let input = try? AVCaptureDeviceInput(device: device) else {
            return status.withLock { $0.problem = "The microphone is not available. Recording without sound." }
        }
        let session = AVCaptureSession(), output = AVCaptureAudioDataOutput()
        guard session.canAddInput(input), session.canAddOutput(output) else { return }
        session.addInput(input)
        session.addOutput(output)
        output.setSampleBufferDelegate(self, queue: queue)
        session.startRunning()
        microphone = session
    }

    private func fail(_ error: (any Error)?) {
        stop()
        status.withLock { $0.problem = "Recording stopped: \(error?.localizedDescription ?? "the file cannot be written")" }
    }
}
