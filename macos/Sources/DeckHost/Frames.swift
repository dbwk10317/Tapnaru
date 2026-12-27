import DeckCore
import Foundation

/// 웹소켓으로 바꾸자는 요청과 답(RFC 6455 4장). 찾아온 태블릿의 요청은 규약에 있는 한 가지와 조금이라도 다르면 받지 않는다. 찾아가는 것은 앱의 문(OBS)뿐이다.
package enum Greeting {
    package static let longest = 8192
    package static let name = "deck.1"
    private static let magic = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
    private static let gap = Array("\r\n\r\n".utf8)

    /// 머리글이 끝나는 자리. 아직 다 오지 않았으면 nil
    package static func end(_ b: [UInt8], from: Int = 0) -> Int? {
        guard b.count >= gap.count else { return nil }
        for i in max(0, from - 3)...(b.count - gap.count) where b[i] == 13 && b[i + 1] == 10 && b[i + 2] == 13 && b[i + 3] == 10 { return i }
        return nil
    }
    /// 첫 줄과 머리글. 이름은 소문자로 적는다. 형식이 다르거나 같은 이름이 두 번 나오면 nil. 규약의 이름만은 여러 줄에 나누어 적을 수 있다.
    private static func parse(_ head: some Sequence<UInt8>) -> (first: [String], fields: [String: String])? {
        // 바이트 하나를 글자 하나로 읽는다. Swift의 글자(Character)로 나누면 CR LF가 한 글자로 묶인다.
        var lines: [[UInt8]] = [[]], after = false
        for b in head {
            if after, b == 10 { lines[lines.count - 1].removeLast(); lines.append([]); after = false; continue }
            lines[lines.count - 1].append(b); after = b == 13
        }
        var fields: [String: String] = [:]
        for l in lines.dropFirst() {
            guard let at = l.firstIndex(of: 58), at > 0, l[..<at].allSatisfy({ $0 > 32 && $0 < 127 }) else { return nil }
            let name = String(decoding: l[..<at], as: UTF8.self).lowercased(), value = trim(String(decoding: l[(at + 1)...], as: UTF8.self))
            if let before = fields[name] { guard name == "sec-websocket-protocol" else { return nil }; fields[name] = before + "," + value } else { fields[name] = value }
        }
        return (lines[0].split(separator: 32, omittingEmptySubsequences: false).map { String(decoding: $0, as: UTF8.self) }, fields)
    }
    private static func trim(_ s: String) -> String { s.trimmingCharacters(in: .whitespaces) }
    private static func has(_ h: [String: String], _ name: String, _ value: String) -> Bool { h[name]?.split(separator: ",").contains { trim(String($0)).lowercased() == value } == true }

    /// 101이면 받아들인다. key는 답에 쓸 값
    package static func judge(_ head: some Sequence<UInt8>) -> (code: Int, key: String) {
        guard let (first, h) = parse(head), first.count == 3, first[0] == "GET", first[2] == "HTTP/1.1" else { return (400, "") }
        if h["origin"] != nil { return (403, "") }                                      // 웹 브라우저
        if first[1] != "/v1" { return (404, "") }
        guard has(h, "upgrade", "websocket"), has(h, "connection", "upgrade"), has(h, "sec-websocket-version", "13"), let key = h["sec-websocket-key"],
              key.utf8.count == 24, let raw = Data(base64Encoded: key), raw.count == 16 else { return (400, "") }
        return has(h, "sec-websocket-protocol", name) ? (101, key) : (404, "")
    }

    package static func answer(_ code: Int, _ key: String) -> [UInt8] {
        guard code == 101 else { return Array("HTTP/1.1 \(code) -\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".utf8) }
        return Array("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: \(seal(key))\r\nSec-WebSocket-Protocol: \(name)\r\n\r\n".utf8)
    }
    private static func seal(_ key: String) -> String { Data(Proof.sha1(Array((key + magic).utf8))).base64EncodedString() }

    // ── 이쪽에서 찾아갈 때 ──

    /// 찾아가는 쪽의 요청. key는 요청마다 새로 고른 16바이트를 적은 것이다.
    package static func ask(_ host: String, _ port: Int, _ name: String, _ key: String) -> [UInt8] {
        Array("GET / HTTP/1.1\r\nHost: \(host):\(port)\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: \(key)\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: \(name)\r\n\r\n".utf8)
    }
    /// 그 요청을 읽고 받아들인 답인가. 부탁하지 않은 것을 쓰겠다고 하면 말이 통하지 않는다.
    package static func accepted(_ head: some Sequence<UInt8>, _ name: String, _ key: String) -> Bool {
        guard let (first, h) = parse(head), first.count >= 2, first[0] == "HTTP/1.1", first[1] == "101" else { return false }
        return has(h, "upgrade", "websocket") && has(h, "connection", "upgrade") && h["sec-websocket-accept"] == seal(key) && has(h, "sec-websocket-protocol", name) && h["sec-websocket-extensions"] == nil
    }
}

/// 상대가 보내는 웹소켓 프레임(RFC 6455 5장). 쓰는 것만 받는다: 글자 프레임과 ping, pong, close.
/// 찾아온 쪽이 보내는 것은 모두 가려져 있고(masked), 찾아간 쪽이 받는 것은 가려져 있지 않다. 받아들일 수 없으면 던진다. 그 줄은 끊는다.
package struct Frames {
    /// close에는 상대가 적은 까닭이 붙는다.
    package enum Piece: Equatable { case text(String), ping([UInt8]), close(Int?) }
    private let longest: Int, masked: Bool
    private var raw: [UInt8] = [], message: [UInt8] = [], open = false
    package init(longest: Int = Limits.messageBytes, masked: Bool = true) { self.longest = longest; self.masked = masked }

    package mutating func feed(_ bytes: some Collection<UInt8>) throws -> [Piece] {
        raw.append(contentsOf: bytes)
        var pieces: [Piece] = [], at = 0
        defer { raw.removeFirst(at) }
        while let (piece, next) = try one(at) { at = next; if let piece { pieces.append(piece) } }
        return pieces
    }
    /// at에서 시작하는 프레임 하나. 다 오지 않았으면 nil. 길이는 내용이 오기 전에 본다.
    private mutating func one(_ at: Int) throws -> (Piece?, Int)? {
        guard raw.count >= at + 2 else { return nil }
        let a = raw[at], b = raw[at + 1], last = a & 0x80 != 0, kind = a & 0x0F
        guard a & 0x70 == 0, (b & 0x80 != 0) == masked else { throw Malformed() }
        var size = Int(b & 0x7F), i = at + 2
        switch size {
        case 126:
            guard raw.count >= i + 2 else { return nil }
            size = Int(raw[i]) << 8 | Int(raw[i + 1]); i += 2
        case 127:
            guard raw.count >= i + 8 else { return nil }
            guard raw[i..<(i + 4)].allSatisfy({ $0 == 0 }) else { throw Malformed() }
            size = raw[(i + 4)..<(i + 8)].reduce(0) { $0 << 8 | Int($1) }; i += 8
        default: break
        }
        switch kind {
        case 0: guard open else { throw Malformed() }
        case 1: guard !open else { throw Malformed() }
        case 8, 9, 10: guard last, size <= 125 else { throw Malformed() }
        default: throw Malformed()
        }
        if kind < 8, size > longest - message.count { throw Malformed() }
        let from = masked ? i + 4 : i, next = from + size
        guard raw.count >= next else { return nil }
        let mask = Array(raw[i..<from]), body = mask.isEmpty ? Array(raw[from..<next]) : [UInt8](unsafeUninitializedCapacity: size) { out, n in for k in 0..<size { out[k] = raw[from + k] ^ mask[k & 3] }; n = size }
        switch kind {
        case 8: return (.close(size < 2 ? nil : Int(body[0]) << 8 | Int(body[1])), next)
        case 9: return (.ping(body), next)
        case 10: return (nil, next)
        default:
            if last, !open { return (.text(try Frames.decode(body)), next) }
            message += body; open = !last
            guard last else { return (nil, next) }
            defer { message = [] }
            return (.text(try Frames.decode(message)), next)
        }
    }
    private static func decode(_ b: [UInt8]) throws -> String { guard let s = String(strict: b) else { throw Malformed() }; return s }

    /// 찾아간 쪽이 보낼 때는 masked를 참으로 한다. 가리는 값은 프레임마다 새로 고른다.
    package static func text(_ s: String, masked: Bool = false) -> [UInt8] { frame(1, Array(s.utf8), masked) }
    package static func pong(_ body: [UInt8], masked: Bool = false) -> [UInt8] { frame(10, body, masked) }
    /// 정상으로 끝낸다(1000).
    package static func close(masked: Bool = false) -> [UInt8] { frame(8, [0x03, 0xE8], masked) }
    private static func frame(_ kind: UInt8, _ body: [UInt8], _ masked: Bool) -> [UInt8] {
        var out: [UInt8] = []; let hidden: UInt8 = masked ? 0x80 : 0; out.reserveCapacity(body.count + 14); out.append(0x80 | kind)
        switch body.count {
        case ...125: out.append(hidden | UInt8(body.count))
        case ...0xFFFF: out += [hidden | 126, UInt8(body.count >> 8), UInt8(body.count & 255)]
        default: out.append(hidden | 127); for s in stride(from: 56, through: 0, by: -8) { out.append(UInt8(body.count >> s & 255)) }
        }
        guard masked else { return out + body }
        let mask = (0..<4).map { _ in UInt8.random(in: 0...255) }, from = out.count + 4
        out += mask; out += body; for i in from..<out.count { out[i] ^= mask[(i - from) & 3] }
        return out
    }
}
