import CoreImage
import Network
import Synchronization

/// Serves JPEG pictures to the app's pages. Listens on 127.0.0.1 only.
nonisolated final class FrameServer: Sendable {
    let port: UInt16
    private let pageOrigin: String
    let capture = Capture()
    private let context = CIContext()
    private let listener = Mutex<NWListener?>(nil)

    init(port: UInt16, pageOrigin: String) {
        self.port = port
        self.pageOrigin = pageOrigin
    }

    func start() throws {
        let parameters = NWParameters.tcp
        parameters.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: NWEndpoint.Port(integerLiteral: port))
        parameters.allowLocalEndpointReuse = true
        let new = try NWListener(using: parameters)
        new.newConnectionHandler = { [weak self] connection in
            connection.start(queue: .global(qos: .userInteractive))
            Task { await self?.serve(connection) }
        }
        new.start(queue: .global())
        listener.withLock { $0 = new }
    }

    private func serve(_ connection: NWConnection) async {
        defer { connection.cancel() }
        var buffer = Data()
        while buffer.count < 8192 {
            guard let end = buffer.firstRange(of: Data("\r\n\r\n".utf8)) else {
                guard let more = await receive(connection) else { return }
                buffer.append(more)
                continue
            }
            let head = String(decoding: buffer[..<end.lowerBound], as: UTF8.self)
            buffer = Data(buffer[end.upperBound...])
            guard await send(await response(to: head), on: connection) else { return }
        }
    }

    private func response(to head: String) async -> Data {
        let lines = head.components(separatedBy: "\r\n")
        let request = lines[0].split(separator: " ")
        var headers: [String: String] = [:]
        for line in lines.dropFirst() {
            let parts = line.split(separator: ":", maxSplits: 1)
            if parts.count == 2 { headers[parts[0].lowercased()] = parts[1].trimmingCharacters(in: .whitespaces) }
        }
        let hosts = ["127.0.0.1:\(port)", "localhost:\(port)"]
        let origins = [pageOrigin] + hosts.map { "http://" + $0 }
        guard request.count == 3, request[0] == "GET", hosts.contains(headers["host"] ?? ""),
              headers["origin"].map(origins.contains) ?? true,
              let url = URLComponents(string: String(request[1])) else {
            return reply("403 Forbidden", text: "forbidden")
        }

        switch url.path {
        case "/frame/mac":
            return await picture(after: url.queryItems?.first { $0.name == "after" }?.value.flatMap(Int.init) ?? 0)
        default:
            return reply("404 Not Found", text: "not found")
        }
    }

    /// Waits for a picture other than number `after`
    private func picture(after: Int) async -> Data {
        let deadline = ContinuousClock.now + .seconds(1)
        while ContinuousClock.now < deadline {
            if let frame = capture.frame(), frame.number != after {
                let quality = CIImageRepresentationOption(rawValue: kCGImageDestinationLossyCompressionQuality as String)
                guard let space = CGColorSpace(name: CGColorSpace.sRGB),
                      let jpeg = context.jpegRepresentation(of: frame.image, colorSpace: space, options: [quality: 0.9]) else { break }
                return reply("200 OK", type: "image/jpeg", body: jpeg,
                             extra: "X-Seq: \(frame.number)\r\nX-Age: \(Int(frame.age * 1000))\r\nX-Level: \(capture.recorder.level)\r\n")
            }
            try? await Task.sleep(for: .milliseconds(4))
        }
        return reply("503 Service Unavailable", text: capture.problem)
    }

    private func reply(_ status: String, text: String) -> Data {
        reply(status, type: "text/plain; charset=utf-8", body: Data(text.utf8))
    }

    private func reply(_ status: String, type: String, body: Data, extra: String = "") -> Data {
        let head = "HTTP/1.1 \(status)\r\nContent-Type: \(type)\r\nContent-Length: \(body.count)\r\n"
            + "Cache-Control: no-store\r\nAccess-Control-Allow-Origin: \(pageOrigin)\r\n"
            + "Access-Control-Expose-Headers: X-Seq, X-Age, X-Level\r\n\(extra)\r\n"
        return Data(head.utf8) + body
    }

    private func receive(_ connection: NWConnection) async -> Data? {
        await withCheckedContinuation { done in
            connection.receive(minimumIncompleteLength: 1, maximumLength: 4096) { data, _, _, _ in
                done.resume(returning: data?.isEmpty == false ? data : nil)
            }
        }
    }

    private func send(_ data: Data, on connection: NWConnection) async -> Bool {
        await withCheckedContinuation { done in
            connection.send(content: data, completion: .contentProcessed { error in
                done.resume(returning: error == nil)
            })
        }
    }
}
